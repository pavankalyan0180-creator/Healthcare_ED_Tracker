import requests

try:
    response = requests.get('http://localhost:3000/api/test')
    print(f"Response status: {response.status_code}")
    print(f"Response content: {response.json()}")
except Exception as e:
    print(f"Error: {str(e)}")
