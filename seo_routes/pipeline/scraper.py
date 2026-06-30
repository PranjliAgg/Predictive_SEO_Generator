import asyncio
import re
from crawl4ai import AsyncWebCrawler, BrowserConfig, CacheMode, CrawlerRunConfig

def chunk_md(markdown_text: str, chunk_size: int = 1000) -> list:
    if not markdown_text or not markdown_text.strip():
        return []
    
    # Strip heavy raw HTML tags if markdown extraction fallback returns markup layouts
    if any(tag in markdown_text.lower() for tag in ["<html", "<body", "<div"]):
        markdown_text = re.sub(r'<script[^>]*>([\s\S]*?)</script>', '', markdown_text)
        markdown_text = re.sub(r'<style[^>]*>([\s\S]*?)</style>', '', markdown_text)
        markdown_text = re.sub(r'<[^>]+>', ' ', markdown_text)
        markdown_text = re.sub(r'\s+', ' ', markdown_text).strip()
        
    if "##" in markdown_text:
        raw_sections = markdown_text.split("\n##")
    else:
        raw_sections = markdown_text.split("\n\n")
        
    chunks = []
    for section in raw_sections:
        section_text = section.strip()
        if not section_text:
            continue
            
        if "##" in markdown_text and not section_text.startswith("#"):
            section_text = f"## {section_text}"
            
        if len(section_text) <= chunk_size:
            chunks.append(section_text)
        else:
            words = section_text.split(" ")
            current_chunk = []
            current_length = 0
            for word in words:
                if current_length + len(word) + 1 > chunk_size:
                    if current_chunk:
                        chunks.append(" ".join(current_chunk))
                    current_chunk = [word]
                    current_length = len(word)
                else:
                    current_chunk.append(word)
                    current_length += len(word) + 1
            if current_chunk:
                chunks.append(" ".join(current_chunk))
                
    return chunks

async def scrape_to_chunks(urls: list) -> list:
    if not urls: 
        return []

    # Injecting stealth parameters to mask automation footprints 
    b_cfg = BrowserConfig(
        headless=True,
        enable_stealth=True,
        verbose=False,
        headers={
            "Accept-Language": "en-IN,en;q=0.9,hi-IN;q=0.8,hi;q=0.7"
        },
        extra_args=[
            "--lang=en-IN,en",
            "--accept-lang=en-IN,en"
        ]
    )
    
    # Enable Magic mode to bypass enterprise anti-bot firewall blockers
    r_cfg = CrawlerRunConfig(
        cache_mode=CacheMode.BYPASS,
        magic=True,
        remove_overlay_elements=True,
        page_timeout=60000,
        delay_before_return_html=2.0,
    )

    all_processed_chunks = []

    async with AsyncWebCrawler(config=b_cfg) as crawler:
        tasks = [crawler.arun(url=url, config=r_cfg) for url in urls]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        for url, result in zip(urls, results):
            if isinstance(result, Exception) or not result.success:
                print(f"[WARNING] Skipping {url} due to connection error.")
                continue
            
            md_clean = ""
            
            # Bulletproof polymorphic verification ladder
            if hasattr(result, "markdown_v2") and result.markdown_v2:
                md_clean = getattr(result.markdown_v2, "raw_markdown", str(result.markdown_v2))
            
            if not md_clean and hasattr(result, "markdown") and result.markdown:
                md_clean = getattr(result.markdown, "raw_markdown", str(result.markdown))
                
            if not md_clean or not md_clean.strip():
                md_clean = result.cleaned_html or result.html or ""

            if not md_clean.strip():
                print(f"[EMPTY] Server blocked data conversion for: {url}")
                continue

            text_chunks = chunk_md(md_clean)
            print(f"[SUCCESS] Parsed {url} -> Compiled {len(text_chunks)} atomic blocks.") 
            
            for chunk in text_chunks:
                all_processed_chunks.append({
                    "url": url,
                    "markdown_content": chunk
                })
                    
        return all_processed_chunks