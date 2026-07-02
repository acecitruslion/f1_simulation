// ==========================================================================
// F1 Strategy Dashboard Logic — app.js
// ==========================================================================

// Global state variables
let strategyCount = 0;
let probabilityChartInstance = null;

// Initialize default strategies on load
document.addEventListener("DOMContentLoaded", () => {
    // 1. Setup default strategies
    addStrategy("One-Stop (M➔H)", [
        { tire: "Medium", laps: 28 },
        { tire: "Hard", laps: 27 }
    ]);
    addStrategy("Two-Stop (S➔M➔M)", [
        { tire: "Soft", laps: 16 },
        { tire: "Medium", laps: 20 },
        { tire: "Medium", laps: 19 }
    ]);

    // 2. Setup button listeners
    document.getElementById("add-strategy-btn").addEventListener("click", () => {
        addStrategy(`Strategy ${strategyCount + 1}`, [{ tire: "Medium", laps: 27 }]);
    });

    // 3. Form submit handler
    document.getElementById("simulation-form").addEventListener("submit", handleFormSubmit);
});

// ==========================================================================
// Dynamic Strategy Builder UI Functions
// ==========================================================================

function addStrategy(name = "", defaultStints = []) {
    strategyCount++;
    const container = document.getElementById("strategies-container");
    const strategyId = `strategy-${strategyCount}`;

    // Create Strategy Card Element
    const card = document.createElement("div");
    card.className = "strategy-card";
    card.id = strategyId;
    card.innerHTML = `
        <div class="strategy-card-header">
            <input type="text" class="strategy-title-input" value="${name}" required>
            <button type="button" class="btn btn-danger btn-sm remove-strategy-btn">×</button>
        </div>
        <div class="stints-list"></div>
        <button type="button" class="btn btn-secondary btn-sm add-stint-btn">+ Add Stint</button>
    `;

    container.appendChild(card);

    // Setup remove listener
    card.querySelector(".remove-strategy-btn").addEventListener("click", () => {
        card.remove();
        checkStrategiesCount();
    });

    // Setup add stint listener
    const stintsList = card.querySelector(".stints-list");
    card.querySelector(".add-stint-btn").addEventListener("click", () => {
        addStintRow(stintsList, "Medium", 15);
    });

    // Add default stints
    defaultStints.forEach(stint => {
        addStintRow(stintsList, stint.tire, stint.laps);
    });

    checkStrategiesCount();
}

function addStintRow(container, tire = "Medium", laps = 15) {
    const row = document.createElement("div");
    row.className = "stint-row";
    row.innerHTML = `
        <select class="stint-compound-select" data-val="${tire.toUpperCase()}">
            <option value="Soft" ${tire.toLowerCase() === "soft" ? "selected" : ""}>Soft</option>
            <option value="Medium" ${tire.toLowerCase() === "medium" ? "selected" : ""}>Medium</option>
            <option value="Hard" ${tire.toLowerCase() === "hard" ? "selected" : ""}>Hard</option>
        </select>
        <input type="number" class="stint-laps-input" value="${laps}" min="1" max="100" required>
        <span class="stint-text">Laps</span>
        <button type="button" class="btn btn-danger btn-sm remove-stint-btn">×</button>
    `;

    container.appendChild(row);

    // Update border color depending on compound
    const select = row.querySelector(".stint-compound-select");
    select.addEventListener("change", (e) => {
        select.setAttribute("data-val", e.target.value.toUpperCase());
    });

    // Setup stint removal
    row.querySelector(".remove-stint-btn").addEventListener("click", () => {
        row.remove();
    });
}

function checkStrategiesCount() {
    const strategies = document.querySelectorAll(".strategy-card");
    const submitBtn = document.getElementById("submit-btn");
    
    // Disable simulation execution if there are zero strategies configured
    if (strategies.length === 0) {
        submitBtn.disabled = true;
        submitBtn.style.opacity = 0.5;
        submitBtn.innerText = "Add at least one strategy";
    } else {
        submitBtn.disabled = false;
        submitBtn.style.opacity = 1;
        submitBtn.innerText = "Run Simulation";
    }
}

// ==========================================================================
// Simulation Orchestration & Polling
// ==========================================================================

async function handleFormSubmit(e) {
    e.preventDefault();

    // 1. Gather configuration details
    const year = parseInt(document.getElementById("year").value, 10);
    const driver = document.getElementById("driver").value.trim().toUpperCase();
    const track_event = document.getElementById("track_event").value.trim();
    const session = document.getElementById("session").value;
    const simulations = parseInt(document.getElementById("simulations").value, 10);

    // 2. Format strategy structs for Pydantic SimulationRequest validation
    const strategies = [];
    const strategyCards = document.querySelectorAll(".strategy-card");
    
    strategyCards.forEach(card => {
        const name = card.querySelector(".strategy-title-input").value.trim();
        const stintRows = card.querySelectorAll(".stint-row");
        const stints = [];

        stintRows.forEach(row => {
            const tire = row.querySelector(".stint-compound-select").value;
            const laps = parseInt(row.querySelector(".stint-laps-input").value, 10);
            stints.push({ tire, laps });
        });

        strategies.push({ name, stints });
    });

    const payload = {
        driver,
        year,
        track_event,
        session,
        strategies_to_test: strategies,
        simulations
    };

    // 3. Update view visibility to show loader panel
    showView("loader");
    updateLoaderText("Triggering Celery Task", "Sending strategy variants to background worker queue...");

    try {
        // Dispatch simulation run to API backend
        const response = await fetch("/api/v1/simulate", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });

        if (!response.ok) {
            throw new Error(`Simulation request failed: ${response.statusText}`);
        }

        const data = await response.json();
        const taskId = data.task_id;

        // Poll Celery results backend until completed
        pollSimulationResults(taskId);

    } catch (err) {
        console.error(err);
        showView("placeholder");
        alert(`Failed to dispatch simulation task: ${err.message}`);
    }
}

function pollSimulationResults(taskId) {
    const pollInterval = setInterval(async () => {
        try {
            const response = await fetch(`/api/v1/results/${taskId}`);
            if (!response.ok) {
                throw new Error("Failed to poll task status.");
            }

            const data = await response.json();

            if (data.status === "completed") {
                clearInterval(pollInterval);
                renderResults(data);
            } else if (data.status === "FAILURE") {
                clearInterval(pollInterval);
                throw new Error("Celery worker failed during Monte Carlo simulation execution.");
            } else {
                // Update text to suggest FastF1 fetch progress
                updateLoaderText(
                    "Downloading Timing Data", 
                    "FastF1 loading session info. This takes 10-20 seconds on cache misses..."
                );
            }

        } catch (err) {
            clearInterval(pollInterval);
            console.error(err);
            showView("placeholder");
            alert(`Simulation polling aborted: ${err.message}`);
        }
    }, 2000);
}

// Helper to handle layout states
function showView(view) {
    const placeholder = document.getElementById("results-placeholder");
    const loader = document.getElementById("results-loader");
    const content = document.getElementById("results-content");

    placeholder.classList.add("hidden");
    loader.classList.add("hidden");
    content.classList.add("hidden");

    if (view === "placeholder") placeholder.classList.remove("hidden");
    if (view === "loader") loader.classList.remove("hidden");
    if (view === "content") content.classList.remove("hidden");
}

function updateLoaderText(title, subtitle) {
    document.getElementById("loader-title").innerText = title;
    document.getElementById("loader-subtitle").innerText = subtitle;
}

// ==========================================================================
// Chart.js Rendering & Table Population
// ==========================================================================

function renderResults(data) {
    showView("content");

    const results = data.results;
    const strategyNames = Object.keys(results);

    // 1. Populate Metrics Row Overview
    document.getElementById("metric-winner").innerText = data.winning_strategy || "N/A";
    
    const basePace = data.base_pace ? `${data.base_pace.toFixed(2)}s` : "N/A";
    const trackTemp = data.track_temp ? `${data.track_temp.toFixed(1)}°C` : "N/A";
    const scProb = data.sc_probability ? `${data.sc_probability.toFixed(1)}%` : "N/A";

    document.getElementById("metric-pace").innerText = basePace;
    document.getElementById("metric-temp").innerText = trackTemp;
    document.getElementById("metric-sc").innerText = scProb;

    // 2. Populate Detailed Stats Table
    const tableBody = document.getElementById("results-table-body");
    tableBody.innerHTML = "";

    strategyNames.forEach(name => {
        const stats = results[name];
        const isWinner = name === data.winning_strategy;
        
        const row = document.createElement("tr");
        if (isWinner) row.className = "text-highlight";
        row.innerHTML = `
            <td><strong>${name}</strong></td>
            <td>${stats.average_time.toFixed(2)}s</td>
            <td>${stats.best_case.toFixed(2)}s</td>
            <td>${stats.worst_case.toFixed(2)}s</td>
            <td>±${stats.std_dev.toFixed(2)}s</td>
            <td>${stats.win_probability.toFixed(1)}%</td>
            <td>${(stats.risk_factor * 100).toFixed(3)}%</td>
        `;
        tableBody.appendChild(row);
    });

    // 3. Render Win Probability Doughnut Chart
    renderProbabilityChart(results, strategyNames);
}

function renderProbabilityChart(results, strategyNames) {
    const ctx = document.getElementById("probability-chart").getContext("2d");

    // Reset previous instance
    if (probabilityChartInstance) {
        probabilityChartInstance.destroy();
    }

    const probabilities = strategyNames.map(name => results[name].win_probability);

    // Dynamic F1 colors for the strategies
    const chartColors = [
        '#ff1801', // F1 red
        '#ffd100', // Yellow
        '#00e676', // Green
        '#00b0ff', // Blue
        '#d500f9'  // Purple
    ];

    probabilityChartInstance = new Chart(ctx, {
        type: 'doughnut',
        data: {
            labels: strategyNames,
            datasets: [{
                data: probabilities,
                backgroundColor: chartColors.slice(0, strategyNames.length),
                borderColor: '#15171e',
                borderWidth: 2
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: {
                    position: 'bottom',
                    labels: { color: '#f0f1f5', font: { family: 'Outfit' } }
                }
            }
        }
    });
}
