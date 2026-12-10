"""
Vector memory package marker for CampaignPilot.

Role in the system : Manages local embeddings, FAISS index persistence, and insight creation.
Read this after    : backend/app/memory/README.md
Key functions      : N/A (package marker)
Design notes       : PostgreSQL `insights` is the source of truth; FAISS is a derived index.
"""
