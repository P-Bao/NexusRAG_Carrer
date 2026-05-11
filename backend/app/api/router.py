"""
NexusRAG API router — aggregates workspace, document, and RAG endpoints.
"""
from fastapi import APIRouter

from app.api.workspaces import router as workspaces_router
from app.api.documents import router as documents_router
from app.api.rag import router as rag_router
from app.api.config import router as config_router
# New module imports
from app.cv_analysis.api.routes.cv import router as cv_router
from app.cv_analysis.api.routes.questions import router as questions_router
from app.evaluation.api.routes.evaluation import router as evaluation_router
from app.career_path_kg.api.routes.career_guidance import router as career_guidance_router
from app.career_path_kg.api.routes.skill_matching import router as skill_matching_router
from app.career_path_kg.api.routes.jd_summarization import router as jd_summarization_router
from app.career_path_kg.api.routes.resume_evaluation import router as resume_evaluation_router

api_router = APIRouter()
api_router.include_router(workspaces_router)
api_router.include_router(documents_router)
api_router.include_router(rag_router)
api_router.include_router(config_router)
# New module inclusions with appropriate prefixes
api_router.include_router(cv_router, prefix="/cv", tags=["cv"])
api_router.include_router(questions_router, prefix="/questions", tags=["questions"])
api_router.include_router(evaluation_router, prefix="/evaluations", tags=["evaluation"])
api_router.include_router(career_guidance_router, prefix="/career-guidance", tags=["career-guidance"])
api_router.include_router(skill_matching_router, prefix="/skill-matching", tags=["skill-matching"])
api_router.include_router(jd_summarization_router, prefix="/jd-summarization", tags=["jd-summarization"])
api_router.include_router(resume_evaluation_router, prefix="/resume-evaluation", tags=["resume-evaluation"])