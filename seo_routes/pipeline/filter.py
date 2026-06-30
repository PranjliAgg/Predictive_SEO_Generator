import config
from urllib.parse import urlparse


def filter_top_links(urls: list, source:str, destination:str) -> list:
    src = source.lower().strip()
    dst = destination.lower().strip()

    valid_patterns = [
        f"{src}-to-{dst}",
        f"{src}-{dst}",
        f"{src}_{dst}"
    ]

    final = []
    for url in urls:
        path = urlparse(url).path.lower()
        if any(pattern in path for pattern in valid_patterns):
            final.append(url)
        if len(final) >= config.MAX_URLS_PER_DOMAIN:
            break
    
    final_pool = final if final else urls
    return final_pool[:config.MAX_URLS_PER_DOMAIN]