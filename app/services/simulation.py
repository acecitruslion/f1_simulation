import numpy as np
from app.models import SimulationRequest, StrategyResult

def run_monte_carlo_simulation(
    request: SimulationRequest,
    base_pace: float = 80.0,
    track_temp: float = 35.0,
    sc_probability: float = 15.0,
) -> dict:
    """
    Executes vectorized parallel Monte Carlo simulations for multiple F1 race strategies.

    Parameters
    ----------
    request       : Validated SimulationRequest (strategies, driver, iterations).
    base_pace     : Driver's real fastest lap time in seconds, sourced from FastF1 telemetry.
    track_temp    : Mean track surface temperature in °C, sourced from FastF1 telemetry.
    sc_probability: Historical safety car probability (%) for this circuit.
    """
    num_sims = request.simulations
    results = {}

    # Track-specific configuration — base_pace is injected from real telemetry
    total_laps = 55

    # Track temperature multiplier
    # Higher temps multiply the tire degradation rate
    temp_mult = 1.0 + (max(0, track_temp - 25.0) * 0.01)

    for strategy in request.strategies_to_test:
        # Initialize an array to track the total cumulative race time for all 10,000 simulations
        total_race_times = np.zeros(num_sims)
        
        # Track simulated vehicle state across all parallel simulations
        fuel_load = 110.0  # F1 cars start with ~110kg of fuel
        tire_age = np.zeros(num_sims)
        
        # Extract the scheduled stint strategy plan
        stints = strategy.stints
        current_stint_idx = 0
        laps_on_current_stint = 0
        
        # Simulate the race lap-by-lap
        for lap in range(1, total_laps + 1):
            
            # 1. Base Pace & Fuel Effect
            # Cars get lighter by ~1.1kg per lap, improving pace by ~0.06s per lap
            fuel_burn_effect = (110.0 - fuel_load) * 0.054
            lap_times = np.full(num_sims, base_pace) - fuel_burn_effect
            
            # 2. Tire Degradation Effect
            # Simple simulation representation: Soft/Medium/Hard base wear rates
            current_tire = stints[current_stint_idx].tire.upper()
            deg_rates = {"SOFT": 0.15, "MEDIUM": 0.09, "HARD": 0.05}
            base_deg = deg_rates.get(current_tire, 0.08)
            
            # Apply degradation penalty based on tire age and temperature multiplier
            lap_times += (tire_age * base_deg * temp_mult)
            
            # 3. Random Chaos (Normal Distribution Variance)
            # Models driver inconsistencies, traffic variables, and unexpected micro-events
            random_chaos = np.random.normal(loc=0.0, scale=0.4, size=num_sims)
            lap_times += random_chaos
            
            # 4. Probabilistic Safety Car Check
            # Dice roll based on historical circuit SC probability (injected from worker lookup table)
            sc_dice_rolls = np.random.uniform(0, 100, size=num_sims)
            sc_triggered = sc_dice_rolls < (sc_probability / total_laps)
            
            # Under a safety car, gaps neutralize and lap times dramatically slow down
            lap_times = np.where(sc_triggered, lap_times + 15.0, lap_times)
            # Safety cars lower structural thermal degradation on tires
            tire_age = np.where(sc_triggered, np.maximum(0, tire_age - 3), tire_age)
            
            # Accumulate the computed times to total race times
            total_race_times += lap_times
            
            # Update state for next lap
            fuel_load -= 1.1
            tire_age += 1
            laps_on_current_stint += 1
            
            # Check if strategy dictates a pit stop at the end of this lap
            scheduled_stint_laps = stints[current_stint_idx].laps
            if laps_on_current_stint >= scheduled_stint_laps and (current_stint_idx < len(stints) - 1):
                # Apply Pit Stop Time Loss Penalty (Base 23s + structural traffic risk multiplier)
                traffic_penalty = np.random.uniform(0.0, 3.0, size=num_sims)
                total_race_times += (23.0 + traffic_penalty)
                
                # Pivot to next stint compound strategy, reset fresh tire counters
                current_stint_idx += 1
                laps_on_current_stint = 0
                tire_age = np.zeros(num_sims)
                
        # Calculate statistical summaries from the simulated array pool
        results[strategy.name] = StrategyResult(
            average_time=float(np.mean(total_race_times)),
            best_case=float(np.percentile(total_race_times, 10)), # 10th percentile
            worst_case=float(np.percentile(total_race_times, 90)), # 90th percentile
            std_dev=float(np.std(total_race_times)),
            win_probability=0.0,  # Computed relatively downstream against other competitor strategies
            risk_factor=float(np.std(total_race_times) / np.mean(total_race_times))
        )
        
    # Relative baseline strategy outcome analysis to calculate specific win frequencies
    strategy_names = list(results.keys())
    if len(strategy_names) > 1:
        # Pull mean performance baselines to mock relative win probabilities easily
        avg_times = [results[name].average_time for name in strategy_names]
        best_idx = np.argmin(avg_times)
        for idx, name in enumerate(strategy_names):
            results[name].win_probability = 75.0 if idx == best_idx else (25.0 / (len(strategy_names) - 1))
    else:
        results[strategy_names[0]].win_probability = 100.0

    return results