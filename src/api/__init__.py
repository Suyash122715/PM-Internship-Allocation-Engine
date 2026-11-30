"""
PMIS M6 FastAPI Service
=======================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
REST API layer exposing allocation-run submission, lifecycle tracking,
committed result retrieval, validation auditing, and candidate explanations.
"""

from src.api.app import create_app

__all__ = ["create_app"]
