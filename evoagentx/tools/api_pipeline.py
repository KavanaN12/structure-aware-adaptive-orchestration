import os
import json
import glob
from typing import List, Dict, Any

from dotenv import load_dotenv

from evoagentx.rag.schema import Query, Document, TextChunk, Corpus, ChunkMetadata
from evoagentx.rag.rag import RAGEngine
from evoagentx.rag.rag_config import RAGConfig, EmbeddingConfig, IndexConfig, RetrievalConfig
from evoagentx.storages.base import StorageHandler
from evoagentx.storages.storages_config import StoreConfig, VectorStoreConfig, DBConfig

# Load environment variables
load_dotenv()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")


def extract_api_info_from_openapi(api_spec: Dict[str, Any]) -> List[Dict[str, str]]:
    functions = []
    
    # Extract basic info
    info = api_spec.get("info", {})
    api_source = info.get("source")
    api_title = info.get("title")
    
    # Extract all endpoints and operations
    paths = api_spec.get("paths", {})
    for path, methods in paths.items():
        for method, operation in methods.items():
            if isinstance(operation, dict):
                operation_id = operation.get("operationId", f"{method}_{path}")
                summary = operation.get("summary", "")
                op_description = operation.get("description", "")
                
                # Combine description text for retrieval
                description_parts = []
                if summary:
                    description_parts.append(summary)
                if op_description:
                    description_parts.append(op_description)
                
                description = " ".join(description_parts)
                
                functions.append({
                    "api_source": api_source,
                    "api_title": api_title,
                    "function_name": operation_id,
                    "description": description
                })
    
    return functions


def load_api_pool(api_pool_dir: str) -> List[Dict[str, str]]:
    all_functions = []
    
    # Find all JSON files
    json_files = glob.glob(os.path.join(api_pool_dir, "*.json"))
    
    print(f"Found {len(json_files)} API files")
    
    for json_file in json_files:
        try:
            with open(json_file, "r", encoding="utf-8") as f:
                api_spec = json.load(f)
                functions = extract_api_info_from_openapi(api_spec)
                all_functions.extend(functions)
                print(f"Loaded: {json_file}")
        except Exception as e:
            print(f"Failed to load {json_file}: {e}")
    
    return all_functions


# Configure storage (SQLite for metadata, FAISS for vectors)
store_config = StoreConfig(
    dbConfig=DBConfig(db_name="sqlite", path="./evoagentx/tools/api_pool/data/api_cache.db"),
    vectorConfig=VectorStoreConfig(vector_name="faiss", dimensions=1536, index_type="flat_l2"),
    graphConfig=None,
    path="./evoagentx/tools/api_pool/data/api_indexing"
)
storage_handler = StorageHandler(storageConfig=store_config)

# Configure RAGEngine - optimized for API retrieval
rag_config = RAGConfig(
    embedding=EmbeddingConfig(
        provider="openai", 
        model_name="text-embedding-3-small", 
        api_key=OPENAI_API_KEY
    ),
    index=IndexConfig(index_type="vector"),
    retrieval=RetrievalConfig(
        retrieval_type="vector", 
        postprocessor_type="simple", 
        top_k=5  # Return top 5 most relevant API functions
    )
)

# Initialize RAGEngine
rag_engine = RAGEngine(config=rag_config, storage_handler=storage_handler)

print("API RAGEngine ready!")


# Step 1: Load and index API Pool
api_pool_dir = "./evoagentx/tools/api_pool"
all_functions = load_api_pool(api_pool_dir)

# Save as JSON file for backup and debugging (actual retrieval uses metadata)
os.makedirs("./evoagentx/tools/api_pool/data", exist_ok=True)
api_json_file = "./evoagentx/tools/api_pool/data/api_pool_functions.json"
with open(api_json_file, "w", encoding="utf-8") as f:
    json.dump(all_functions, f, ensure_ascii=False, indent=2)

print(f"\nAPI info written to: {api_json_file}")

# Create individual document for each function
documents = []
for i, func in enumerate(all_functions):
    # Use description directly as text content
    doc_text = func['description']
    doc = Document(
        text=doc_text,
        metadata=ChunkMetadata(
            doc_id=f"func_{i}",
            custom_fields={
                "function_id": i,
                "function_name": func["function_name"],
                "api_title": func["api_title"],
                "api_source": func["api_source"],
                "description": func["description"]  # Save complete description in metadata
            }
        )
    )
    documents.append(doc)

# Create Corpus directly from Document objects
print("\nCreating chunks...")
chunks = []
for i, doc in enumerate(documents):
    chunk = TextChunk(
        text=doc.text,
        metadata=doc.metadata,
        chunk_id=doc.doc_id
    )
    chunks.append(chunk)
    if (i + 1) % 10 == 0:
        print(f"  Created {i + 1}/{len(documents)} chunks")

print(f"Chunks created, total {len(chunks)}")

corpus = Corpus(chunks=chunks, corpus_id="api_pool_corpus")
print("\nAdding to vector index (may take time to generate embeddings via OpenAI API)...")
rag_engine.add(index_type="vector", nodes=corpus, corpus_id="api_pool_corpus")
print("Vector indexing complete!")

print("API Pool indexed successfully!")
print(f"Total functions indexed: {len(all_functions)}\n")

# Save index to disk
rag_engine.save(output_path="./evoagentx/tools/api_pool/data/indexing", corpus_id="api_pool_corpus", index_type="vector")
print("Index saved to ./evoagentx/tools/api_pool/data/indexing")


def search_api_functions(query_str: str, top_k: int = 3) -> List[Dict[str, str]]:
    # RAG retrieval
    query = Query(query_str=query_str, top_k=top_k)
    result = rag_engine.query(query, corpus_id="api_pool_corpus")
    
    functions = []
    for chunk in result.corpus.chunks:
        # Extract API info directly from metadata custom_fields
        custom_fields = chunk.metadata.custom_fields
        if custom_fields:
            func_info = {
                "api_source": custom_fields.get("api_source"),
                "api_title": custom_fields.get("api_title"),
                "function_name": custom_fields.get("function_name"),
                "description": custom_fields.get("description", chunk.text)
            }
            functions.append(func_info)
    
    return functions


def get_api_spec_by_title(api_title: str, api_pool_dir: str = "./evoagentx/tools/api_pool") -> Dict[str, Any]:
    json_files = glob.glob(os.path.join(api_pool_dir, "*.json"))
    
    for json_file in json_files:
        try:
            with open(json_file, "r", encoding="utf-8") as f:
                api_spec = json.load(f)
                if api_spec.get("info", {}).get("title") == api_title:
                    return api_spec
        except Exception as e:
            print(f"Failed to read {json_file}: {e}")
    
    return None


def get_function_details(function_name: str, api_title: str) -> Dict[str, Any]:
    api_spec = get_api_spec_by_title(api_title)
    
    if not api_spec:
        return {"error": f"API not found: {api_title}"}
    
    # Locate corresponding function
    paths = api_spec.get("paths", {})
    for path, methods in paths.items():
        for method, operation in methods.items():
            if isinstance(operation, dict) and operation.get("operationId") == function_name:
                return {
                    "api_title": api_title,
                    "function_name": function_name,
                    "method": method.upper(),
                    "path": path,
                    "summary": operation.get("summary", ""),
                    "description": operation.get("description", ""),
                    "parameters": operation.get("parameters", []),
                }
    
    return {"error": f"Function not found: {function_name}"}


# Step 2: Test query - retrieve appropriate API function based on user question
test_queries = [
    "I need to get weather information for a city.",
    "How can I get weather forecast the day after tomorrow?",
]

print("\n" + "="*80)
print("Testing API Retrieval")
print("="*80)

for query_str in test_queries:
    print(f"\nUser query: {query_str}")
    print("-" * 80)
    
    # Search relevant functions
    functions = search_api_functions(query_str, top_k=2)
    
    print(f"Found {len(functions)} relevant functions:\n")
    
    for i, func in enumerate(functions, 1):
        print(f"Candidate {i}:")
        print(f"  Function Name: {func['function_name']}")
        print(f"  API Source: {func['api_source']}")
        print(f"  API Title: {func['api_title']}")
        print(f"  Description: {func['description']}")
        
        # Get detailed info (including parameters)
        details = get_function_details(func['function_name'], func['api_title'])
        if "error" not in details:
            print(f"  Method: {details['method']} {details['path']}")
            if details['parameters']:
                print("  Parameters:")
                for param in details['parameters']:
                    required = "(Required)" if param.get('required') in ['true', True] else "(Optional)"
                    print(f"    - {param.get('name')} {required}: {param.get('description', '')}")
        print()

# Note: Do not clear index, preserving for subsequent queries
# If cleanup is needed, uncomment the line below:
# rag_engine.clear(corpus_id="api_pool_corpus")
