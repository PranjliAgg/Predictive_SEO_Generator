import config
from google import genai
import pipeline.embeddings as embeddings

client = genai.Client(api_key=config.GEMINI_API_KEY)


def retrieve_top_k_chunks(query: str, dataset: list, top_k: int = 3) -> list:
    query_vector = embeddings.get_embeddings(query)
    if not query_vector:
        return dataset[:top_k]
    
    scored_chunks = []
    for chunk in dataset:
        chunk_vector = chunk.get("embedding")
        if chunk_vector:
            score = embeddings.cosine_similarity(query_vector, chunk_vector)
            scored_chunks.append((score, chunk))

    scored_chunks.sort(key=lambda x: x[0], reverse=True)
    return [chunk for score, chunk in scored_chunks[:top_k]]



def gen_seo_audit(source: str, destination: str, raw_data_list: list[dict]) -> str | None:
    
    our_chunks = [item for item in raw_data_list if item.get("site_type")=="our_site"]
    competitor_chunks = [item for item in raw_data_list if item.get("site_type")=="competitor"]

    if not competitor_chunks:
        print("Warning: No competitor chunks found in dataset to perform retrieval against.")

    vulnerability_hits = retrieve_top_k_chunks(
        query="interactive tools widgets calculators tables pricing flight schedules metrics data", 
        dataset=competitor_chunks, 
        top_k=6
    )
    intent_hits = retrieve_top_k_chunks(
        query="headings structure hierarchy architecture keywords layout search intent", 
        dataset=competitor_chunks, 
        top_k=6
    )

    seen_contents = set()
    unique_comp_chunks = []

    for chunk in (vulnerability_hits + intent_hits):
        content_body = chunk.get("markdown_content", "").strip()
        if content_body and content_body not in seen_contents:
            seen_contents.add(content_body)
            unique_comp_chunks.append(chunk)

    competitor_context = ""
    for item in unique_comp_chunks:
        competitor_context += f"URL: {item.get('url')} (Domain: {item.get('domain')})\n{item.get('markdown_content')}\n\n---\n\n"

    our_context = "\n\n".join([c.get('markdown_content', '') for c in our_chunks])


    prompt = f"""
    You are an expert Enterprise SEO Strategist conducting a competitive analysis for the travel route: {source.upper()} to {destination.upper()}.
    
    OUR LANDING PAGE COPY (First-Party Chunks):
    {our_context if our_context.strip() else "No page currently indexed or ranking for this specific destination route."}
    
    COMPETITOR LANDING PAGES COPY (High-Relevance Snippets via Local Vector Retrieval):
    {competitor_context if competitor_context.strip() else "No competitive structural layouts available."}
    
    Provide an aggressive, data-backed SEO Gap Analysis addressing the following instructions:
    1. Content Vulnerabilities: Identify what specific functional blocks, interactive elements, data structures, or tools competitors feature that our landing page misses.
    2. Intent Alignment: Contrast how their layout heading structure hierarchy captures commercial/informational search intent compared to ours.
    3. 3-Step Action Plan: Provide exactly three concrete layout adjustments or actionable copywriting tweaks we must implement immediately on our page to outrank them.
    """

    try:
        print(f"Sending {len(unique_comp_chunks)} high-relevance chunks to Gemini...")
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=prompt,
        )

        markdown_content = response.text
        file_name = f"seo_audit_{source}_{destination}.md".replace(" ", "_").replace("/", "_")

        with open(file_name, "w", encoding="utf-8") as file:
            file.write(markdown_content)
            
        print(f"Successfully generated local audit report file: {file_name}")
        return markdown_content

    except Exception as e:
        print(f"Critical error during Gemini content generation step: {e}")
        return None