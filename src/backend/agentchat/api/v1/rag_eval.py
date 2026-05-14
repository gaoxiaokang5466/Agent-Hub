from fastapi import APIRouter, Depends
from loguru import logger

from agentchat.api.services.rag_evaluation import RagEvaluationService
from agentchat.api.services.user import UserPayload, get_login_user
from agentchat.schema.rag_eval import RagCompareRequest, RagEvalRequest
from agentchat.schema.schemas import UnifiedResponseModel, resp_200, resp_500

router = APIRouter(tags=["RAG-Evaluation"])


@router.post("/rag/evaluate", response_model=UnifiedResponseModel)
async def evaluate_rag(
    *,
    eval_req: RagEvalRequest,
    login_user: UserPayload = Depends(get_login_user),
):
    try:
        result = await RagEvaluationService.evaluate(eval_req)
        return resp_200(data=result.model_dump())
    except Exception as err:
        logger.error(err)
        return resp_500(message=str(err))


@router.post("/rag/compare", response_model=UnifiedResponseModel)
async def compare_rag(
    *,
    compare_req: RagCompareRequest,
    login_user: UserPayload = Depends(get_login_user),
):
    try:
        result = await RagEvaluationService.compare(compare_req)
        return resp_200(data=result.model_dump())
    except Exception as err:
        logger.error(err)
        return resp_500(message=str(err))
