import requests
import config

def discover_links(source: str, destination: str, domain: str) -> list:
    url = "https://serpapi.com/search"
    params = {
        "q" : f"site:{domain} {source} to {destination} flights",
        "api_key": config.SERP_API_KEY,
        "engine": "google",
        "num": 5
    }
    try:
        print(f"Discovering links for: {source} -> {destination}")
        response = requests.get(
            url,
            params= params,
            timeout=10
        )
        results = response.json().get("organic_results", [])
        return [result.get("link") for result in results if result.get("link")]
    except Exception as e:
        print(f"Error during link discovery: {e}")
        return []