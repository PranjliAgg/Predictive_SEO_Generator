import asyncio
import sys
import re

import config
import database
import pipeline.discovery as discovery
import pipeline.filter as filter
import pipeline.scraper as scraper
import pipeline.analyzer as analyzer
import pipeline.embeddings as embeddings


async def main(source: str, destination:str, force_refresh: bool = False):
    src = source.lower().strip()
    dst = destination.lower().strip()

    is_cached = False
    platform_lowest_price = None
    calculated_comp_price = None

    if database.is_cache_fresh(src, dst) and not force_refresh:
        print(f"Using cached data for: {src} -> {dst}")
        working_dataset = database.fetch_cache_md(src, dst)
        is_cached = True
        cache_entry = database.cache_col.find_one({"route_id": f"{src}_{dst}"})
        if cache_entry:
            platform_lowest_price = cache_entry.get("platform_lowest_price")
            calculated_comp_price = cache_entry.get("competitor_price")
    
    else:
        print(f"Discovering links for: {src} -> {dst}")
        freshly_scraped_chunks = []

        print(f"Searching links for OUR domain: {config.OUR_DOMAIN}")
        discovered = discovery.discover_links(src, dst, config.OUR_DOMAIN)
        final_links = filter.filter_top_links(discovered, src, dst)
        print(f"Scraping verified links: {final_links}")
        scraped_chunks_our = await scraper.scrape_to_chunks(final_links)

        client_discovered_prices = []
        for chunk in scraped_chunks_our:  
            content = chunk.get("markdown_content", "")
            if not content:  
                continue  

            price_matches_our = re.findall(r'\₹\s*(\d+(?:\.\d{2})?)', content)
            for p in price_matches_our:
                try:
                    client_discovered_prices.append(float(p))
                except ValueError:
                    continue
               
            vector = embeddings.get_embeddings(content)
            freshly_scraped_chunks.append({
                "domain": config.OUR_DOMAIN,
                "site_type": "our_site",
                "url": chunk["url"],
                "markdown_content": content,
                "embedding": vector
            })

        if client_discovered_prices:
           platform_lowest_price = min(client_discovered_prices)
           print(f"[PRICE SCRAPER] Discovered dynamic client baseline fare: ${platform_lowest_price}")

        all_discovered_prices = []
        
        for domain in config.TARGET_DOMAINS:
            print(f"Searching links for COMPETITOR domain: {domain}")
            discovered = discovery.discover_links(src, dst, domain)
            final_links = filter.filter_top_links(discovered, src, dst)
            print(f"Scraping verified links: {final_links}")
            scraped_chunks_comp = await scraper.scrape_to_chunks(final_links)

            for chunk in scraped_chunks_comp:
                content = chunk.get("markdown_content", "")
                if not content:  
                    continue

                price_matches = re.findall(r'\₹\s*(\d+(?:\.\d{2})?)', content)
                for p in price_matches:
                    try:
                        all_discovered_prices.append(float(p))
                    except ValueError:
                        continue
                   
                vector = embeddings.get_embeddings(content)
                freshly_scraped_chunks.append({
                    "domain": domain,
                    "site_type": "competitor",
                    "url": chunk["url"],
                    "markdown_content": content,
                    "embedding": vector
                })
            
        if all_discovered_prices:
            calculated_comp_price = min(all_discovered_prices)
            print(f"[PRICE EXTRACTION] Found competitor lowest market price: {calculated_comp_price}")
        
        database.overwrite_cache(src, dst, freshly_scraped_chunks)
        working_dataset = freshly_scraped_chunks
    

    print(f"Analyzing through Gemini..")
    analysis_report = analyzer.gen_seo_audit(src, dst, working_dataset)
    report_string = "Report not generated"

    print("-------------- COMPETITIVE SEO REPORT ----------------")
    if analysis_report:
        print("Report generated successfully.")
        report_string = analysis_report
    else:
        print("Failed to generate report.")

    return report_string, is_cached, calculated_comp_price, platform_lowest_price



if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: python main.py <source_city> <destination_city>")
        sys.exit(1)
    src_input = sys.argv[1]
    dst_input = sys.argv[2]

    asyncio.run(main(src_input, dst_input))