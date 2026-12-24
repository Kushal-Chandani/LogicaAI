import stripe
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel

from app.auth import AuthUser, get_current_user
from app.config import Settings, get_settings
from app.supabase_repo import SupabaseRepository, repo_dep

router = APIRouter(prefix="/billing", tags=["billing"])

# Delayed payment methods complete checkout as "unpaid" and send the second event
# once the money arrives. Granting is idempotent per checkout session.
CHECKOUT_EVENTS = {"checkout.session.completed", "checkout.session.async_payment_succeeded"}
PAID_STATUSES = {"paid", "no_payment_required"}


class RedeemCouponRequest(BaseModel):
    code: str


class CheckoutSessionResponse(BaseModel):
    checkout_url: str


@router.get("/history")
async def credit_history(
    user: AuthUser = Depends(get_current_user), repo: SupabaseRepository = Depends(repo_dep)
) -> list[dict]:
    """The latest credit changes, newest first."""
    return await repo.list_credit_history(user.id)


@router.post("/redeem-coupon")
async def redeem_coupon(
    body: RedeemCouponRequest,
    user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    repo: SupabaseRepository = Depends(repo_dep),
) -> dict:
    if body.code.strip().upper() != settings.logicaai_coupon_code:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid coupon code")
    await repo.sync_profile(user.id, user.email)
    return await repo.redeem_coupon(user.id, body.code.strip().upper())


@router.post("/create-checkout-session", response_model=CheckoutSessionResponse)
async def create_checkout_session(
    user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    repo: SupabaseRepository = Depends(repo_dep),
) -> CheckoutSessionResponse:
    await repo.sync_profile(user.id, user.email)
    stripe.api_key = settings.stripe_secret_key
    session = stripe.checkout.Session.create(
        mode="payment",
        line_items=[{"price": settings.stripe_price_id, "quantity": 1}],
        success_url=f"{settings.frontend_url}/paywall?payment=success",
        cancel_url=f"{settings.frontend_url}/paywall?payment=cancelled",
        client_reference_id=user.id,
        customer_email=user.email,
        metadata={"user_id": user.id, "credits": str(settings.logicaai_initial_credits)},
    )
    return CheckoutSessionResponse(checkout_url=session.url)


@router.post("/webhook")
async def stripe_webhook(
    request: Request,
    settings: Settings = Depends(get_settings),
    repo: SupabaseRepository = Depends(repo_dep),
) -> dict[str, str]:
    payload = await request.body()
    signature = request.headers.get("stripe-signature")
    if not signature:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing Stripe signature")

    try:
        event = stripe.Webhook.construct_event(payload, signature, settings.stripe_webhook_secret)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid Stripe webhook") from exc

    if event["type"] in CHECKOUT_EVENTS:
        session = event["data"]["object"]
        if session.get("payment_status") not in PAID_STATUSES:
            return {"status": "awaiting_payment"}
        user_id = session.get("client_reference_id") or session.get("metadata", {}).get("user_id")
        if not user_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing user reference")
        await repo.grant_payment_credits(
            user_id=user_id,
            stripe_session_id=session["id"],
            stripe_customer_id=session.get("customer"),
            amount_total=session.get("amount_total"),
            currency=session.get("currency"),
            credits=int(session.get("metadata", {}).get("credits", settings.logicaai_initial_credits)),
        )
    return {"status": "ok"}


stripe_webhook_alias = stripe_webhook
