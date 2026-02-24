# my_agent/tools.py
# These are simple demo tools so we can write meaningful trajectory tests.
# In your real project, replace these with your actual tools.

def get_weather(city: str) -> dict:
    """
    Get the current weather for a given city.
    
    Args:
        city: The name of the city to get weather for.
        
    Returns:
        A dictionary with weather information.
    """
    # Simulated weather data - in production this would call a real API
    weather_data = {
        "singapore": {"temperature": 31, "condition": "Humid and sunny", "humidity": 85},
        "london": {"temperature": 12, "condition": "Cloudy with rain", "humidity": 78},
        "new york": {"temperature": 18, "condition": "Partly cloudy", "humidity": 60},
        "tokyo": {"temperature": 22, "condition": "Clear skies", "humidity": 55},
    }
    
    city_lower = city.lower()
    if city_lower in weather_data:
        data = weather_data[city_lower]
        return {
            "city": city,
            "temperature_celsius": data["temperature"],
            "condition": data["condition"],
            "humidity_percent": data["humidity"],
        }
    else:
        return {"city": city, "error": f"Weather data not available for {city}"}


def calculate(operation: str, a: float, b: float) -> dict:
    """
    Perform a basic arithmetic calculation.
    
    Args:
        operation: The operation to perform. One of: add, subtract, multiply, divide.
        a: The first number.
        b: The second number.
        
    Returns:
        A dictionary with the result.
    """
    operations = {
        "add": lambda x, y: x + y,
        "subtract": lambda x, y: x - y,
        "multiply": lambda x, y: x * y,
        "divide": lambda x, y: x / y if y != 0 else None,
    }
    
    if operation not in operations:
        return {"error": f"Unknown operation: {operation}. Use: add, subtract, multiply, divide"}
    
    if operation == "divide" and b == 0:
        return {"error": "Cannot divide by zero"}
    
    result = operations[operation](a, b)
    return {
        "operation": operation,
        "a": a,
        "b": b,
        "result": result,
    }


def get_product_info(product_id: str) -> dict:
    """
    Look up product information by product ID.
    
    Args:
        product_id: The product identifier (e.g. 'PROD001').
        
    Returns:
        A dictionary with product details.
    """
    products = {
        "PROD001": {"name": "Laptop Pro", "price": 1299.99, "stock": 15, "category": "Electronics"},
        "PROD002": {"name": "Wireless Mouse", "price": 29.99, "stock": 150, "category": "Accessories"},
        "PROD003": {"name": "USB-C Hub", "price": 49.99, "stock": 75, "category": "Accessories"},
        "PROD004": {"name": "Monitor 27inch", "price": 399.99, "stock": 8, "category": "Electronics"},
    }
    
    if product_id in products:
        return {"product_id": product_id, **products[product_id]}
    else:
        return {"product_id": product_id, "error": f"Product {product_id} not found"}