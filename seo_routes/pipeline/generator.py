import config
from google import genai
from google.genai import types
from pydantic import BaseModel
import json
import asyncio
import requests

import database

client = genai.Client(api_key=config.GEMINI_API_KEY)

class StructuredOutput(BaseModel):
    title_tag: str
    meta_description: str
    route_data: str


async def generate_route_content(
        source: str,
        destination: str,
        audit_report: str,
        our_site_chunks: list,
        max_words: int,
        history: list,
        competitor_price: float | None = None,
        platform_lowest_price: float | None = None
    ):

    formatted_contents = []
    route_id = f"{source.lower().strip()}_{destination.lower().strip()}"

    # Fetch fractional, live user retention weights from PostgreSQL views
    signals = database.fetch_live_section_signals(route_id)
    
    # ── STEP 1: CONSTRUCT THE DYNAMIC ATTENTION GUIDELINES ──
    optimization_directives = ""
    if signals:
        optimization_directives += "\n🚨 LIVE USER RETENTION ENGINE ALERTS FOR THIS SPECIFIC CORRIDOR:\n"
        for section, duration in signals.items():
            optimization_directives += f"- The section layout matching class/id '{section}' commands an average dwell time of {duration} seconds.\n"
        
        intro_time = signals.get('intro', 5.0)
        pricing_time = signals.get('pricing', 0.0)
        
        if intro_time < 3.0:
            optimization_directives += "⚠️ WARNING: Users bounce immediately during the introductory copy. Minimize the intro segment to under 2 short sentences and proceed straight to data tables.\n"
        if pricing_time > 15.0:
            optimization_directives += "🔥 INSIGHT: The pricing module commands high user focus. Expand on fare components, transparency notes, and CTA anchors within or adjacent to that block.\n"
    else:
        optimization_directives += "\nℹ️ SYSTEM STATUS: No historic behavioral patterns recorded yet for this route. Default to industry standard high-converting wireframes (Intro -> Pricing -> FAQ).\n"

    # INITIAL GENERATION PASS
    if not history:
       our_data_context = ""
       for idx, chunk in enumerate(our_site_chunks, 1):
           our_data_context += f"Data Block {idx}:\n{chunk.get('markdown_content', '')}\n\n"

       comp_str = f"${competitor_price}" if competitor_price else "Unknown"
       ota_str = f"${platform_lowest_price}" if platform_lowest_price else "Unknown"

       price_delta_str = "Unknown"
       if platform_lowest_price and competitor_price:
           price_delta_str = f"${round(platform_lowest_price - competitor_price, 2)}"

       # ── STEP 2: EMBED STRUCTURAL MATRIX INSTRUCTIONS FOR ALL VARIANTS ──
       prompt = f"""
       You are an elite Travel UX Copywriter and SEO Specialist for an aggregate Online Travel Agency.
       Your goal is to write a high-converting, deeply authoritative, and highly condensed flight route optimization block for the {source} to {destination} corridor.

       CRITICAL BUSINESS METRICS:
       - Our lowest platform ticket fare: {ota_str}
       - Observed market competitor price: {comp_str}
       - Price Margin Variance: {price_delta_str}

       COMPETITIVE GAP ANALYSIS REPORT:
       {audit_report}

       CORE CONTENT ASSETS (Incorporate context accurately):
       {our_data_context}
       
       {optimization_directives}

       OUTPUT PACKAGING INSTRUCTIONS (CRITICAL FOR PARSING):
       You MUST structure your entire response using the exact layout structure below. Start with the metadata block, insert the literal string marker '|||CONTENT|||', and then stream out the content body copy. Do not include markdown code block backticks (```) around the JSON.

       |||METADATA|||
       {{
         "title_tag": "Baseline SEO Page Title Layout",
         "meta_description": "A compelling meta description under 160 characters.",
         "optimization_candidates": [
            {{
              "variant_id": "var_seo_control",
              "headline_text": "A primary keyword-focused layout headline tailored for this corridor.",
              "is_mobile_focused": false
            }},
            {{
              "variant_id": "var_seo_scarcity_urgent",
              "headline_text": "An aggressive, high-urgency headline leveraging ticket price savings and availability countdowns.",
              "is_mobile_focused": true
            }},
            {{
              "variant_id": "var_seo_value_proposition",
              "headline_text": "A value-focused headline highlighting transparency, airline options, and fare discounts.",
              "is_mobile_focused": false
            }}
         ]
       }}
       |||CONTENT|||

       OUTPUT STRUCTURAL MANDATES:
       1. Generate EXACTLY ONE cohesive, fluid marketing copy paragraph. 
       2. Do NOT generate multiple sections, markdown headers (e.g., #, ##), bullet points, tables, or separate line-break blocks.
       3. Do NOT wrap text inside HTML structural nodes (no <section>, <div>, or <p> tags). Output strictly raw, clean text strings.
       4. Embed an interactive tracking CTA footprint naturally at the end of this paragraph using this literal syntax pattern: 
          <button id=\"cta_book_now\" onclick=\"TravelAnalytics.trackClick('cta_book_now', 'Book Flight Now')\">Book Flight</button>
       
       Execute copywriting generation within a target boundary of {max_words} words for this single paragraph.
       """

       formatted_contents.append(
           types.Content(role="user", parts=[types.Part.from_text(text=prompt)])
       )

    # REVISION SESSION EDIT LOOP
    else:
        for turn in history:
            role = "model" if turn["role"] == "model" else "user"
            formatted_contents.append(
                types.Content(role=role, parts=[types.Part.from_text(text=turn["text"])])
            )

        latest_user_instruction = history[-1]["text"]

        edit_prompt = f"""
        The user wants to modify the previously generated route description text.
        User Feedback Request: "{latest_user_instruction}"

        CRITICAL DIRECTIVES FOR REGENERATION:
        - Do NOT change the SEO title_tag or meta_description. They are locked.
        - Do NOT include the markers "|||METADATA|||" or "|||CONTENT|||".
        - Do NOT output any JSON blocks.
        - Maintain all original factual constraints (prices, airline choices, and line boundaries).
        - Stream back ONLY the raw, updated body copy paragraph text. Do not output multiple sections or HTML elements.
        """

        formatted_contents[-1] = types.Content(
            role="user",
            parts=[types.Part.from_text(text=edit_prompt)]
        )

    accumulated_body_copy = ""
    extracted_title = ""
    extracted_meta = ""
    metadata_json = {}
    metadata_sent = False

    # ASYNCHRONOUS TOKEN STREAM EXECUTION
    try:
        response_stream = client.models.generate_content_stream(
            model='gemini-2.5-flash',
            contents=formatted_contents
        )
        accumulated_text = ""
        last_yielded_index = 0

        for chunk in response_stream:
            if not chunk.text:
                continue
            accumulated_text += chunk.text

            await asyncio.sleep(0.01)

            if not history:
                if not metadata_sent and "|||CONTENT|||" in accumulated_text:
                    parts = accumulated_text.split("|||CONTENT|||")
                    metadata_part = parts[0].replace("|||METADATA|||", "").strip()

                    try:
                        metadata_json = json.loads(metadata_part)

                        extracted_title = metadata_json.get("title_tag", "")
                        extracted_meta = metadata_json.get("meta_description", "")

                        yield {
                            "event": "metadata",
                            "data": json.dumps(metadata_json)
                        }
                        metadata_sent = True

                        remaining_content = parts[1]
                        if remaining_content:
                            accumulated_body_copy += remaining_content
                            yield {
                                "event": "content",
                                "data": remaining_content
                            }
                        last_yielded_index = len(accumulated_text)
                    except json.JSONDecodeError:
                        continue

                elif metadata_sent:
                    new_chunk_segment = accumulated_text[last_yielded_index:]
                    if new_chunk_segment:
                        accumulated_body_copy += new_chunk_segment
                        yield {
                            "event": "content",
                            "data": new_chunk_segment
                        }
                        last_yielded_index = len(accumulated_text)

            else:
                new_chunk_segment = accumulated_text[last_yielded_index:]
                if new_chunk_segment:
                    accumulated_body_copy += new_chunk_segment
                    yield f"event: content\ndata: {new_chunk_segment}\n\n"
                    last_yielded_index = len(accumulated_text)

        # ── STEP 3: FULLY DYNAMIC MACHINE LEARNING OPTIMIZATION ROUTER ──
        if not history and extracted_title:
            word_count = len(accumulated_body_copy.split())
            title_len = len(extracted_title)
            meta_len = len(extracted_meta)
            
            our_p = float(platform_lowest_price or 0)
            comp_p = float(competitor_price or 0)
            price_delta = round(our_p - comp_p, 2)

            # Build core content schema payload
            mongo_payload = {
                "route_id": route_id,
                "public_content": accumulated_body_copy,
                "title_tag": extracted_title,
                "meta_description": extracted_meta,
                "features": {
                    "word_count": int(word_count),
                    "title_length": int(title_len),
                    "meta_length": int(meta_len),
                    "our_price": our_p,
                    "competitor_price": comp_p,
                    "price_delta": price_delta
                }
            }

            # Map Gemini's creative variants array out of parsed metadata
            candidates = metadata_json.get("optimization_candidates", [])
            
            # Bulletproof fallback engine protection layer
            if not candidates:
                candidates = [
                    {
                        "variant_id": "var_seo_control",
                        "headline_text": extracted_title,
                        "is_mobile_focused": False,
                        "estimated_dwell_time": float(signals.get('intro', 12.5))
                    }
                ]
            else:
                # Merge fractional attention times out of PostgreSQL views per section
                for candidate in candidates:
                    section_target = 'pricing' if candidate.get('is_mobile_focused') else 'intro'
                    candidate['estimated_dwell_time'] = float(signals.get(section_target, 15.0))

            optimization_payload = {
                "route_id": route_id,
                "candidates": candidates
            }
            
            try:
                print("📊 [CROSS-SYSTEM LINK] Posting dynamic copy variations to XGBoost Engine Cluster...")
                target_url = "http://127.0.0.1:8001/api/optimize/score-layout".strip()
                score_response = requests.post(
                    target_url,
                    json=optimization_payload,
                    timeout=5.0
                )
                if score_response.status_code == 200:
                    ml_result = score_response.json()
                    winner = ml_result["winning_variant"]
                    print(f"🏆 [ML SELECTION] Winning UX Headline Isolated: '{winner['headline_text']}' ({winner['predicted_conversion_rate']:.2f}%)")
                    
                    # Intercept title and swap with the mathematical winner before committing
                    mongo_payload["title_tag"] = winner["headline_text"]
                    mongo_payload["features"]["predicted_conversion_index"] = winner["predicted_conversion_rate"]
            except Exception as e:
                print(f"⚠️ [ML SELECTION] Analytics scoring cluster unreachable, fallback initiated: {e}")

            # Commit the optimized text document directly to Mongo
            print(f"💾 [MONGO WRITE] Committing automated feature document for route: {route_id}")
            database.generated_content_col.update_one(
                {"route_id": route_id},
                {"$set": mongo_payload},
                upsert=True
            )

        yield {
            "event": "done",
            "data": "complete"
        }

    except Exception as e:
        yield {
            "event": "error",
            "data": f"Streaming pipeline error: {str(e)}"
        }