from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from config import AZURE_SEARCH_ENDPOINT, AZURE_SEARCH_KEY, AZURE_SEARCH_INDEXES

def azure_doc_search(user_question, top_results=6):
    """
    Searches across all Azure Cognitive Search indexes for the given user_question
    and returns concatenated document contents as a single string.
    """
    merged_docs = []

    for index in AZURE_SEARCH_INDEXES:
        if not index.strip():
            continue

        search_client = SearchClient(
            endpoint=AZURE_SEARCH_ENDPOINT,
            index_name=index.strip(),
            credential=AzureKeyCredential(AZURE_SEARCH_KEY)
        )

        results = search_client.search(search_text=user_question, top=top_results)
        merged_docs.extend(list(results))

    # Merge the document contents into a single text
    sources = "\n\n".join(
        doc.get("merged_content") or doc.get("content") or "" 
        for doc in merged_docs
    )

    return sources.strip()
