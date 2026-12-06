"""意图识别 API。"""
from fastapi import APIRouter

from app.schemas.intent import IntentRecognizeRequest, IntentRecognizeResponse
from app.services.intent_service import IntentService

router = APIRouter()
intent_service = IntentService()


@router.post("/recognize", response_model=IntentRecognizeResponse, summary="识别意图")
async def recognize(req: IntentRecognizeRequest):
    result = await intent_service.recognize(req.text, req.user_id)
    return IntentRecognizeResponse(intent=result)


@router.get("/intents", summary="意图列表")
async def list_intents():
    return [
        {"code": code, **config}
        for code, config in intent_service.INTENT_CONFIGS.items()
    ]
