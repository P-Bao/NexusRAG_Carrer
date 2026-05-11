from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Dict, Any

from app.career_path_kg.downstream_tasks.skill_based_matching import (
    compute_job_score,
    rank_jobs_for_resume,
    rank_resumes_for_job,
)

router = APIRouter(prefix="/skill-matching", tags=["skill-matching"])


class JobMatchRequest(BaseModel):
    cv_skills: List[str]
    job_requirements: List[Dict[str, Any]]


class JobRankingRequest(BaseModel):
    cv_skills: List[str]
    jobs: List[Dict[str, Any]]


class ResumeRankingRequest(BaseModel):
    job_requirements: List[Dict[str, Any]]
    resumes: List[Dict[str, Any]]


@router.post("/job-score")
async def compute_job_match_score(request: JobMatchRequest):
    """
    Compute match score between CV skills and a single job requirements
    """
    try:
        # Note: This would require a CVProcessor instance which needs a model
        # For demonstration, we'll return a placeholder
        return {
            "message": "Job scoring endpoint available",
            "cv_skills_count": len(request.cv_skills),
            "job_requirements_count": len(request.job_requirements),
            "note": "Full implementation requires CVProcessor model initialization"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/rank-jobs")
async def rank_jobs(request: JobRankingRequest):
    """
    Rank multiple jobs based on CV skills
    """
    try:
        # Note: This would require a CVProcessor instance which needs a model
        return {
            "message": "Job ranking endpoint available",
            "cv_skills_count": len(request.cv_skills),
            "jobs_count": len(request.jobs),
            "note": "Full implementation requires CVProcessor model initialization"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/rank-resumes")
async def rank_resumes(request: ResumeRankingRequest):
    """
    Rank multiple resumes based on job requirements
    """
    try:
        # Note: This would require a CVProcessor instance which needs a model
        return {
            "message": "Resume ranking endpoint available",
            "job_requirements_count": len(request.job_requirements),
            "resumes_count": len(request.resumes),
            "note": "Full implementation requires CVProcessor model initialization"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/health")
async def skill_matching_health():
    """Health check for skill matching service"""
    return {"status": "healthy", "service": "skill-matching"}
