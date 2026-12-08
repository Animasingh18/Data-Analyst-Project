import numpy as np
import matplotlib.pyplot as plt

# Given values
market_size = 5000       # maximum demand
price_sensitivity = 5    # slope
price_interval = 0.5     # step size

# Generate price range (0 to saturating price)
saturating_price = market_size / price_sensitivity  # demand = 0 at this price
prices = np.arange(0, saturating_price + price_interval, price_interval)

# Demand function
demand = market_size - price_sensitivity * prices

# Revenue function
revenue = prices * demand

# Profit function (assuming cost per unit = 0, since not given)
profit = revenue.copy()

# Find optimized values
max_revenue_index = np.argmax(revenue)
max_profit_index = np.argmax(profit)

optimal_price_revenue = prices[max_revenue_index]
optimal_price_profit = prices[max_profit_index]

print("=== Numerical Results ===")
print(f"Saturating Price: {saturating_price}")
print(f"Optimal Price (Revenue Max): {optimal_price_revenue}, Revenue = {revenue[max_revenue_index]}")
print(f"Optimal Price (Profit Max): {optimal_price_profit}, Profit = {profit[max_profit_index]}")

# Plotting
plt.figure(figsize=(10,6))

# Revenue curve
plt.plot(prices, revenue, label="Revenue", color="blue")
plt.scatter(optimal_price_revenue, revenue[max_revenue_index], color="blue", marker="o",
            label=f"Max Revenue @ {optimal_price_revenue:.2f}")

# Profit curve
plt.plot(prices, profit, label="Profit", color="green")
plt.scatter(optimal_price_profit, profit[max_profit_index], color="green", marker="s",
            label=f"Max Profit @ {optimal_price_profit:.2f}")

plt.title("Revenue and Profit vs Price")
plt.xlabel("Price")
plt.ylabel("Value")
plt.legend()
plt.grid(True)
plt.s