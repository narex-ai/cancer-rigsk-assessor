"""PDF Ingestion Script for NG12 Guidelines.

This module handles:
1. Parsing the NG12 PDF document
2. Chunking the text with page metadata
3. Creating embeddings using sentence-transformers
4. Storing in ChromaDB vector database
"""

import os
import re
import logging
from pathlib import Path
from typing import List, Dict, Any, Tuple
import fitz  # PyMuPDF
import chromadb
from chromadb.config import Settings as ChromaSettings
from sentence_transformers import SentenceTransformer

from config import settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class PDFProcessor:
    """Processes PDF documents and extracts text with metadata."""
    
    def __init__(self, pdf_path: Path):
        self.pdf_path = pdf_path
        
    def extract_text_with_pages(self) -> List[Dict[str, Any]]:
        """Extract text from PDF with page numbers."""
        pages_content = []
        
        try:
            doc = fitz.open(str(self.pdf_path))
            logger.info(f"Opened PDF with {len(doc)} pages")
            
            for page_num in range(len(doc)):
                page = doc[page_num]
                text = page.get_text("text")
                
                # Clean up the text
                text = self._clean_text(text)
                
                if text.strip():
                    pages_content.append({
                        "page": page_num + 1,  # 1-indexed
                        "text": text,
                    })
            
            doc.close()
            logger.info(f"Extracted text from {len(pages_content)} pages")
            
        except Exception as e:
            logger.error(f"Error extracting PDF: {e}")
            raise
            
        return pages_content
    
    def _clean_text(self, text: str) -> str:
        """Clean extracted text."""
        # Remove excessive whitespace
        text = re.sub(r'\s+', ' ', text)
        # Remove page headers/footers patterns (common in NICE PDFs)
        text = re.sub(r'Suspected cancer: recognition and referral \(NG12\)', '', text)
        text = re.sub(r'© NICE \d{4}\. All rights reserved\.', '', text)
        return text.strip()


class TextChunker:
    """Chunks text into smaller pieces with overlap."""
    
    def __init__(self, chunk_size: int = 1000, chunk_overlap: int = 200):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
    
    def chunk_pages(self, pages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Chunk pages into smaller pieces while preserving metadata."""
        chunks = []
        chunk_id = 0
        
        for page_data in pages:
            page_num = page_data["page"]
            text = page_data["text"]
            
            # Split text into sentences for better chunking
            sentences = self._split_into_sentences(text)
            
            current_chunk = ""
            for sentence in sentences:
                if len(current_chunk) + len(sentence) <= self.chunk_size:
                    current_chunk += " " + sentence if current_chunk else sentence
                else:
                    if current_chunk:
                        chunks.append({
                            "chunk_id": f"ng12_{page_num:04d}_{chunk_id:02d}",
                            "page": page_num,
                            "text": current_chunk.strip(),
                        })
                        chunk_id += 1
                        
                        # Start new chunk with overlap
                        overlap_text = current_chunk[-self.chunk_overlap:] if len(current_chunk) > self.chunk_overlap else current_chunk
                        current_chunk = overlap_text + " " + sentence
                    else:
                        current_chunk = sentence
            
            # Don't forget the last chunk
            if current_chunk.strip():
                chunks.append({
                    "chunk_id": f"ng12_{page_num:04d}_{chunk_id:02d}",
                    "page": page_num,
                    "text": current_chunk.strip(),
                })
                chunk_id += 1
        
        logger.info(f"Created {len(chunks)} chunks from {len(pages)} pages")
        return chunks
    
    def _split_into_sentences(self, text: str) -> List[str]:
        """Split text into sentences."""
        # Simple sentence splitting
        sentences = re.split(r'(?<=[.!?])\s+', text)
        return [s.strip() for s in sentences if s.strip()]


class VectorStoreManager:
    """Manages the ChromaDB vector store."""
    
    def __init__(self, persist_dir: Path = None, collection_name: str = None):
        self.persist_dir = persist_dir or settings.VECTOR_DB_DIR
        self.collection_name = collection_name or settings.COLLECTION_NAME
        
        # Ensure directory exists
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        
        # Initialize ChromaDB with persistent storage
        self.client = chromadb.PersistentClient(
            path=str(self.persist_dir),
            settings=ChromaSettings(anonymized_telemetry=False)
        )
        
        # Initialize embedding model
        self.embedding_model = SentenceTransformer(settings.EMBEDDING_MODEL)
        logger.info(f"Loaded embedding model: {settings.EMBEDDING_MODEL}")
        
    def create_collection(self, recreate: bool = False) -> chromadb.Collection:
        """Create or get the collection."""
        if recreate:
            try:
                self.client.delete_collection(self.collection_name)
                logger.info(f"Deleted existing collection: {self.collection_name}")
            except Exception:
                pass
        
        collection = self.client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"}
        )
        logger.info(f"Collection '{self.collection_name}' ready with {collection.count()} documents")
        return collection
    
    def add_chunks(self, collection: chromadb.Collection, chunks: List[Dict[str, Any]]):
        """Add chunks to the collection with embeddings."""
        if not chunks:
            logger.warning("No chunks to add")
            return
        
        # Prepare data for ChromaDB
        ids = [chunk["chunk_id"] for chunk in chunks]
        documents = [chunk["text"] for chunk in chunks]
        metadatas = [{"page": chunk["page"], "chunk_id": chunk["chunk_id"]} for chunk in chunks]
        
        # Generate embeddings
        logger.info("Generating embeddings...")
        embeddings = self.embedding_model.encode(documents, show_progress_bar=True)
        
        # Add to collection in batches
        batch_size = 100
        for i in range(0, len(chunks), batch_size):
            end_idx = min(i + batch_size, len(chunks))
            collection.add(
                ids=ids[i:end_idx],
                documents=documents[i:end_idx],
                metadatas=metadatas[i:end_idx],
                embeddings=embeddings[i:end_idx].tolist()
            )
            logger.info(f"Added chunks {i+1} to {end_idx}")
        
        logger.info(f"Added {len(chunks)} chunks to collection")
    
    def search(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        """Search the vector store for relevant chunks."""
        collection = self.client.get_collection(self.collection_name)
        
        # Generate query embedding
        query_embedding = self.embedding_model.encode([query])[0].tolist()
        
        # Search
        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            include=["documents", "metadatas", "distances"]
        )
        
        # Format results
        search_results = []
        if results and results["ids"] and results["ids"][0]:
            for i, doc_id in enumerate(results["ids"][0]):
                search_results.append({
                    "chunk_id": doc_id,
                    "text": results["documents"][0][i],
                    "page": results["metadatas"][0][i].get("page"),
                    "distance": results["distances"][0][i] if results["distances"] else None,
                    "relevance_score": 1 - results["distances"][0][i] if results["distances"] else None
                })
        
        return search_results


def ingest_pdf(pdf_path: Path = None, recreate: bool = True) -> Tuple[int, int]:
    """
    Main function to ingest the NG12 PDF into the vector store.
    
    Args:
        pdf_path: Path to the PDF file
        recreate: Whether to recreate the collection from scratch
        
    Returns:
        Tuple of (number of pages, number of chunks)
    """
    pdf_path = pdf_path or settings.PDF_PATH
    
    logger.info(f"Starting PDF ingestion: {pdf_path}")
    
    # Extract text from PDF
    processor = PDFProcessor(pdf_path)
    pages = processor.extract_text_with_pages()
    
    # Chunk the text
    chunker = TextChunker(
        chunk_size=settings.CHUNK_SIZE,
        chunk_overlap=settings.CHUNK_OVERLAP
    )
    chunks = chunker.chunk_pages(pages)
    
    # Store in vector database
    vector_store = VectorStoreManager()
    collection = vector_store.create_collection(recreate=recreate)
    vector_store.add_chunks(collection, chunks)
    
    logger.info(f"Ingestion complete: {len(pages)} pages, {len(chunks)} chunks")
    return len(pages), len(chunks)


def get_vector_store() -> VectorStoreManager:
    """Get a VectorStoreManager instance."""
    return VectorStoreManager()


if __name__ == "__main__":
    """Run PDF ingestion as a standalone script."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Ingest NG12 PDF into vector store")
    parser.add_argument(
        "--pdf",
        type=str,
        default=None,
        help="Path to the PDF file"
    )
    parser.add_argument(
        "--recreate",
        action="store_true",
        help="Recreate the collection from scratch"
    )
    
    args = parser.parse_args()
    
    pdf_path = Path(args.pdf) if args.pdf else None
    num_pages, num_chunks = ingest_pdf(pdf_path, args.recreate)
    
    print(f"\n✓ Successfully ingested NG12 PDF")
    print(f"  - Pages processed: {num_pages}")
    print(f"  - Chunks created: {num_chunks}")
    print(f"  - Vector store location: {settings.VECTOR_DB_DIR}")

