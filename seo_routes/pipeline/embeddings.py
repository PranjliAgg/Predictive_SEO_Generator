import config
from sentence_transformers import SentenceTransformer
import numpy as np

model = SentenceTransformer('all-MiniLM-L6-v2')


def get_embeddings(text: str) -> list:
    if not text.strip():
        return []
    
    try:
        embedding = model.encode(text, convert_to_numpy=True)
        return embedding.tolist()
    except Exception as e:
        print("Local embedding error: ", e)
        return []
    

def cosine_similarity(v1: list, v2: list) -> float:
    arr1 = np.array(v1)
    arr2 = np.array(v2)

    dot_product = np.dot(arr1, arr2)
    norm_v1 = np.linalg.norm(arr1)
    norm_v2 = np.linalg.norm(arr2)

    if norm_v1==0 or norm_v2==0:
        return 0.0
    
    return float(dot_product / (norm_v1 * norm_v2))