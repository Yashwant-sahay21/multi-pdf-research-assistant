
from fastapi import APIRouter, UploadFile, File, HTTPException
from pathlib import Path
import shutil

from app.rag.pdf_loader import load_pdf
from app.rag.chunker import split_documents
from app.rag.metadata import extract_metadata
from app.rag.vector_store import load_vector_store

router = APIRouter()

DATA_FOLDER = "data"


@router.post("/upload")
async def upload_pdf(file: UploadFile = File(...)):

    # Validate filename
    if not file.filename:
        raise HTTPException(
            status_code=400,
            detail="Filename is missing."
        )

    filename = Path(file.filename).name

    if not filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=400,
            detail="Only PDF files are allowed."
        )

    Path(DATA_FOLDER).mkdir(exist_ok=True)

    file_path = Path(DATA_FOLDER) / filename

    try:
        # Save uploaded PDF
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        # Extract PDF pages
        documents = load_pdf(str(file_path))

        if not documents:
            raise HTTPException(
                status_code=400,
                detail="No readable content found in the PDF."
            )

        # Extract metadata
        metadata = extract_metadata(
            documents,
            str(file_path)
        )

        # Split PDF into chunks
        chunks = split_documents(documents)

        if not chunks:
            raise HTTPException(
                status_code=400,
                detail="No text chunks could be generated."
            )

        # Attach metadata to every chunk
        for chunk in chunks:
            chunk.metadata.update(metadata)
            chunk.metadata["filename"] = filename

        # Load ChromaDB
        vectordb = load_vector_store()

        # Remove previously indexed chunks for this PDF only
        vectordb.delete(
            where={"filename": filename}
        )

        # Insert the newly generated chunks
        vectordb.add_documents(chunks)

        return {
            "message": "PDF uploaded and indexed successfully.",
            "filename": filename,
            "pages": len(documents),
            "chunks": len(chunks)
        }

    except HTTPException:
        raise

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"PDF processing failed: {str(e)}"
        )

    finally:
        await file.close()
