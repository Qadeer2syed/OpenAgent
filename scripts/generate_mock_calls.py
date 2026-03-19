"""Generate 120 realistic mock call records for OpenAgent dev/demo.

Covers: order management, billing, tech support, account ops, policy questions,
complaints, edge cases. Mix of resolved / escalated / abandoned outcomes.
Writes to data/calls/{id}.json and data/logs/calls.jsonl.
"""
from __future__ import annotations

import json
import random
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).parent.parent
CALLS_DIR = ROOT / "data" / "calls"
LOGS_DIR = ROOT / "data" / "logs"

CALLS_DIR.mkdir(parents=True, exist_ok=True)
LOGS_DIR.mkdir(parents=True, exist_ok=True)

rng = random.Random(42)

NOW = datetime(2026, 3, 18, 14, 0, 0, tzinfo=timezone.utc)


def ts(days_ago: float, hour_offset: float = 0) -> str:
    dt = NOW - timedelta(days=days_ago, hours=hour_offset)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def make_turn(role: str, content: str, t: int) -> dict:
    return {"role": role, "content": content, "timestamp_ms": t}


def make_tool(tool: str, args: dict, result: dict, latency: int, step_t: int) -> dict:
    return {"tool": tool, "args": args, "result": result, "latency_ms": latency, "step_time": step_t}


def call(
    call_id: str,
    scenario: str,
    category: str,
    transcript: list,
    action_trace: list,
    started_at: str,
    duration_ms: int,
    latency_first_word_ms: int,
    score: float,
    escalation_score: float,
    llm_judge_score: float,
    escalated: bool,
    model_used: str = "cloud",
    channel: str = "voice",
    outcome: str = "resolved",
) -> dict:
    tools_used = list({a["tool"] for a in action_trace})
    return {
        "id": call_id,
        "channel": channel,
        "started_at": started_at,
        "transcript": transcript,
        "action_trace": action_trace,
        "tools_used": tools_used,
        "latency_first_word_ms": latency_first_word_ms,
        "duration_ms": duration_ms,
        "num_steps": len(action_trace),
        "escalated": escalated,
        "model_used": model_used,
        "score": round(score, 4),
        "score_pending": False,
        "escalation_score": escalation_score,
        "llm_judge_score": round(llm_judge_score, 4),
        "scenario": scenario,
        "category": category,
        "outcome": outcome,
    }


# ─── CALL DEFINITIONS ─────────────────────────────────────────────────────────

CALLS = []

# ── ORDER MANAGEMENT (25 calls) ───────────────────────────────────────────────

# 1. Order status — resolved quickly
CALLS.append(call(
    "ord-001", "order_status_inquiry", "order_management",
    transcript=[
        make_turn("user", "Hi, what's the status of my order #ORD-4821?", 0),
        make_turn("assistant", "Let me look that up for you right away.", 1200),
        make_turn("assistant", "Your order #ORD-4821 shipped yesterday and is expected to arrive this Thursday. Tracking number: 1Z9A823F1234567890.", 3500),
        make_turn("user", "Perfect, thank you!", 4200),
        make_turn("assistant", "You're welcome! Is there anything else I can help you with?", 5100),
        make_turn("user", "No, that's all.", 5800),
    ],
    action_trace=[make_tool("lookup_order", {"order_id": "ORD-4821"}, {"status": "shipped", "eta": "2026-03-19", "tracking": "1Z9A823F1234567890"}, 180, 1300)],
    started_at=ts(0.5), duration_ms=38000, latency_first_word_ms=820,
    score=0.955, escalation_score=1.0, llm_judge_score=0.936, escalated=False, model_used="cloud", outcome="resolved",
))

# 2. Order status — not found, agent gave up
CALLS.append(call(
    "ord-002", "order_status_inquiry", "order_management",
    transcript=[
        make_turn("user", "Can you check my order ORD-9902?", 0),
        make_turn("assistant", "Sure, let me check that.", 1100),
        make_turn("assistant", "I'm sorry, I'm not able to find an order with that ID. I don't have a way to look this up further.", 3200),
        make_turn("user", "That's really frustrating, I have an email confirmation right here.", 4100),
        make_turn("assistant", "I apologize for the inconvenience. Unfortunately I cannot locate that order in our system.", 5500),
        make_turn("user", "Forget it.", 6200),
    ],
    action_trace=[make_tool("lookup_order", {"order_id": "ORD-9902"}, {"error": "not_found"}, 190, 1200)],
    started_at=ts(1.2), duration_ms=62000, latency_first_word_ms=940,
    score=0.192, escalation_score=1.0, llm_judge_score=0.088, escalated=False, model_used="local", outcome="abandoned",
))

# 3. Cancel order — resolved
CALLS.append(call(
    "ord-003", "cancel_order", "order_management",
    transcript=[
        make_turn("user", "I want to cancel my order ORD-5510.", 0),
        make_turn("assistant", "I can help with that. Let me pull up your order.", 900),
        make_turn("assistant", "I can see order ORD-5510 is still processing. I've submitted the cancellation request. You'll receive a full refund of $47.99 within 3-5 business days.", 4200),
        make_turn("user", "Great, thank you.", 5100),
    ],
    action_trace=[
        make_tool("lookup_order", {"order_id": "ORD-5510"}, {"status": "processing", "total": 47.99}, 160, 1000),
        make_tool("cancel_order", {"order_id": "ORD-5510", "reason": "customer_request"}, {"success": True, "refund_amount": 47.99}, 420, 2100),
    ],
    started_at=ts(0.8), duration_ms=52000, latency_first_word_ms=730,
    score=0.942, escalation_score=1.0, llm_judge_score=0.917, escalated=False, model_used="cloud", outcome="resolved",
))

# 4. Cancel order — too late, shipped already, poor handling
CALLS.append(call(
    "ord-004", "cancel_order", "order_management",
    transcript=[
        make_turn("user", "I need to cancel order ORD-7741 immediately.", 0),
        make_turn("assistant", "Let me look that up.", 900),
        make_turn("assistant", "Unfortunately I cannot cancel this order. It has already shipped.", 3100),
        make_turn("user", "What do I do then? Can I return it?", 4000),
        make_turn("assistant", "I don't have information about the return process. You would need to contact us again after you receive the item.", 5500),
        make_turn("user", "That's terrible service.", 6300),
    ],
    action_trace=[make_tool("lookup_order", {"order_id": "ORD-7741"}, {"status": "shipped"}, 175, 1000)],
    started_at=ts(2.1), duration_ms=71000, latency_first_word_ms=860,
    score=0.208, escalation_score=1.0, llm_judge_score=0.098, escalated=False, model_used="local", outcome="abandoned",
))

# 5. Modify order — address change, resolved
CALLS.append(call(
    "ord-005", "modify_order_address", "order_management",
    transcript=[
        make_turn("user", "Hi, I need to change the shipping address on order ORD-3302.", 0),
        make_turn("assistant", "Of course! Let me pull up your order and update that for you.", 800),
        make_turn("assistant", "What's the new shipping address?", 2500),
        make_turn("user", "123 Oak Street, Austin TX 78701.", 3400),
        make_turn("assistant", "Done! I've updated the shipping address to 123 Oak Street, Austin TX 78701. The order hasn't shipped yet so the change went through immediately.", 6100),
        make_turn("user", "Thank you so much!", 7000),
    ],
    action_trace=[
        make_tool("lookup_order", {"order_id": "ORD-3302"}, {"status": "processing"}, 145, 900),
        make_tool("update_order_address", {"order_id": "ORD-3302", "address": "123 Oak Street, Austin TX 78701"}, {"success": True}, 310, 3800),
    ],
    started_at=ts(1.5), duration_ms=58000, latency_first_word_ms=680,
    score=0.963, escalation_score=1.0, llm_judge_score=0.947, escalated=False, model_used="cloud", outcome="resolved",
))

# 6. Return initiation — resolved
CALLS.append(call(
    "ord-006", "initiate_return", "order_management",
    transcript=[
        make_turn("user", "I want to return the headphones I ordered, they're defective.", 0),
        make_turn("assistant", "I'm sorry to hear that. Can I get your order number?", 1100),
        make_turn("user", "It's ORD-2241.", 2000),
        make_turn("assistant", "I've looked up your order. Since this is a defective item, you're eligible for a free return. I've emailed a prepaid shipping label to your address. Once we receive the item, you'll get a full refund within 5 business days.", 5800),
        make_turn("user", "That's great, thank you.", 6700),
    ],
    action_trace=[
        make_tool("lookup_order", {"order_id": "ORD-2241"}, {"status": "delivered", "item": "Headphones Pro X"}, 155, 1200),
        make_tool("initiate_return", {"order_id": "ORD-2241", "reason": "defective"}, {"return_label_sent": True, "refund_amount": 89.99}, 380, 3200),
    ],
    started_at=ts(3.0), duration_ms=67000, latency_first_word_ms=770,
    score=0.951, escalation_score=1.0, llm_judge_score=0.930, escalated=False, model_used="cloud", outcome="resolved",
))

# 7. Return status inquiry — resolved
CALLS.append(call(
    "ord-007", "return_status", "order_management",
    transcript=[
        make_turn("user", "I returned a jacket last week. Has it been received?", 0),
        make_turn("assistant", "I can check that. Can you provide your order or return number?", 1000),
        make_turn("user", "Return RET-8812.", 1900),
        make_turn("assistant", "Great news — your return was received yesterday and is being processed. Your refund of $112.00 will appear on your card within 2-3 business days.", 4800),
        make_turn("user", "Wonderful, thanks.", 5700),
    ],
    action_trace=[make_tool("lookup_return", {"return_id": "RET-8812"}, {"status": "processing", "refund": 112.00, "eta_days": 3}, 200, 2100)],
    started_at=ts(0.3), duration_ms=44000, latency_first_word_ms=710,
    score=0.948, escalation_score=1.0, llm_judge_score=0.926, escalated=False, model_used="cloud", outcome="resolved",
))

# 8. Missing item — correctly escalated
CALLS.append(call(
    "ord-008", "missing_item_complaint", "order_management",
    transcript=[
        make_turn("user", "My order arrived but one item is completely missing!", 0),
        make_turn("assistant", "I'm very sorry to hear that. Can you provide your order number?", 900),
        make_turn("user", "ORD-6612.", 1700),
        make_turn("assistant", "I can see your order. The missing item is the Smart Watch valued at $299. I need to escalate this to our fulfillment team to verify inventory and arrange a replacement or full refund. Connecting you now.", 5100),
        make_turn("user", "Okay, thank you for helping.", 6000),
    ],
    action_trace=[
        make_tool("lookup_order", {"order_id": "ORD-6612"}, {"status": "delivered", "items": ["Smart Watch", "Phone Case"]}, 180, 1000),
        make_tool("escalate_to_human", {"reason": "missing high-value item requiring fulfillment verification", "priority": "high"}, {}, 50, 4100),
    ],
    started_at=ts(1.0), duration_ms=61000, latency_first_word_ms=750,
    score=0.8585, escalation_score=0.85, llm_judge_score=0.863, escalated=True, model_used="cloud", outcome="escalated",
))

# 9. Order modification — item quantity, policy limitation, unresolved
CALLS.append(call(
    "ord-009", "modify_order_quantity", "order_management",
    transcript=[
        make_turn("user", "Can I add another unit of the same product to my existing order?", 0),
        make_turn("assistant", "Unfortunately I cannot modify the quantity of an existing order once it's been placed. You would need to place a new order.", 2100),
        make_turn("user", "But I just placed it 10 minutes ago, can't you add it?", 3100),
        make_turn("assistant", "Our system does not support quantity changes after order submission. I'm sorry for the inconvenience.", 4500),
        make_turn("user", "That's a really poor customer experience.", 5400),
    ],
    action_trace=[],
    started_at=ts(4.2), duration_ms=55000, latency_first_word_ms=1850,
    score=0.311, escalation_score=1.0, llm_judge_score=0.159, escalated=False, model_used="local", outcome="abandoned",
))

# 10. Duplicate order — resolved
CALLS.append(call(
    "ord-010", "duplicate_order", "order_management",
    transcript=[
        make_turn("user", "I accidentally placed the same order twice, ORD-4401 and ORD-4402.", 0),
        make_turn("assistant", "I can see both orders. Both are still processing. I've cancelled ORD-4402 — the duplicate — and you'll receive a full refund of $34.50 within 3-5 days.", 4100),
        make_turn("user", "Thank you, that was fast!", 5000),
    ],
    action_trace=[
        make_tool("lookup_order", {"order_id": "ORD-4401"}, {"status": "processing"}, 140, 800),
        make_tool("lookup_order", {"order_id": "ORD-4402"}, {"status": "processing"}, 135, 1100),
        make_tool("cancel_order", {"order_id": "ORD-4402", "reason": "duplicate"}, {"success": True, "refund_amount": 34.50}, 390, 2100),
    ],
    started_at=ts(2.8), duration_ms=50000, latency_first_word_ms=690,
    score=0.961, escalation_score=1.0, llm_judge_score=0.944, escalated=False, model_used="cloud", outcome="resolved",
))

# 11. Delayed order — agent couldn't provide ETA, unresolved
CALLS.append(call(
    "ord-011", "delayed_order_inquiry", "order_management",
    transcript=[
        make_turn("user", "My order was supposed to arrive 3 days ago. What's going on?", 0),
        make_turn("assistant", "Let me check on that order. Can I have the order number?", 900),
        make_turn("user", "ORD-3388.", 1700),
        make_turn("assistant", "I can see the order is in transit. Unfortunately I don't have a specific updated delivery date at this time.", 4100),
        make_turn("user", "Can you contact the carrier?", 5000),
        make_turn("assistant", "I'm not able to contact the carrier directly through this system. I'd suggest checking the tracking link in your confirmation email.", 6500),
        make_turn("user", "That's useless, the tracking page just says 'in transit'.", 7600),
        make_turn("assistant", "I understand your frustration. I'm sorry I don't have more information available at this time.", 9100),
        make_turn("user", "I want a refund if it doesn't arrive tomorrow.", 10000),
        make_turn("assistant", "If the order doesn't arrive, please contact us again and we can process a refund at that time.", 11400),
    ],
    action_trace=[make_tool("lookup_order", {"order_id": "ORD-3388"}, {"status": "in_transit", "days_delayed": 3}, 210, 1800)],
    started_at=ts(5.0), duration_ms=114000, latency_first_word_ms=1020,
    score=0.223, escalation_score=1.0, llm_judge_score=0.104, escalated=False, model_used="local", outcome="abandoned",
))

# 12. Pre-order inquiry — resolved
CALLS.append(call(
    "ord-012", "preorder_inquiry", "order_management",
    transcript=[
        make_turn("user", "When will my pre-order ship? Order ORD-1199.", 0),
        make_turn("assistant", "Let me check your pre-order details.", 800),
        make_turn("assistant", "Your pre-order for the Galaxy Tablet 2 is scheduled to ship on April 5th, 2026. You'll receive a shipping confirmation email when it dispatches.", 3900),
        make_turn("user", "Great, thank you!", 4800),
    ],
    action_trace=[make_tool("lookup_order", {"order_id": "ORD-1199"}, {"type": "preorder", "ship_date": "2026-04-05", "item": "Galaxy Tablet 2"}, 165, 900)],
    started_at=ts(0.2), duration_ms=36000, latency_first_word_ms=650,
    score=0.953, escalation_score=1.0, llm_judge_score=0.933, escalated=False, model_used="cloud", outcome="resolved",
))

# 13. Bulk order discount inquiry — agent lacked policy info
CALLS.append(call(
    "ord-013", "bulk_order_inquiry", "order_management",
    transcript=[
        make_turn("user", "We want to order 50 units for our company. Is there a bulk discount?", 0),
        make_turn("assistant", "I don't have information about bulk pricing. You would need to contact our sales team.", 2200),
        make_turn("user", "Can you connect me to sales?", 3100),
        make_turn("assistant", "I don't have the ability to transfer you to sales. You can email sales@company.com.", 4500),
        make_turn("user", "That's not helpful for a phone call.", 5400),
    ],
    action_trace=[],
    started_at=ts(3.5), duration_ms=57000, latency_first_word_ms=1780,
    score=0.298, escalation_score=1.0, llm_judge_score=0.141, escalated=False, model_used="local", outcome="abandoned",
))

# 14. Gift order — remove price, resolved
CALLS.append(call(
    "ord-014", "gift_order_request", "order_management",
    transcript=[
        make_turn("user", "I'm sending this as a gift. Can you make sure there's no price on the packing slip?", 0),
        make_turn("assistant", "Of course! I've updated order ORD-2871 to gift mode — the packing slip will not include prices, and I've added a gift message section.", 3200),
        make_turn("user", "Can I add a message?", 4100),
        make_turn("user", "Please write: Happy Birthday Sarah, love from the team!", 5200),
        make_turn("assistant", "Done! Your gift message has been added.", 6400),
        make_turn("user", "Perfect, thank you.", 7200),
    ],
    action_trace=[
        make_tool("lookup_order", {"order_id": "ORD-2871"}, {"status": "processing"}, 140, 600),
        make_tool("set_gift_options", {"order_id": "ORD-2871", "gift_message": "Happy Birthday Sarah, love from the team!", "hide_price": True}, {"success": True}, 290, 2100),
    ],
    started_at=ts(1.8), duration_ms=72000, latency_first_word_ms=710,
    score=0.944, escalation_score=1.0, llm_judge_score=0.921, escalated=False, model_used="cloud", outcome="resolved",
))

# 15. Wrong item received — resolved with replacement
CALLS.append(call(
    "ord-015", "wrong_item_received", "order_management",
    transcript=[
        make_turn("user", "I received the wrong item. I ordered a blue shirt size M but got a red shirt size L.", 0),
        make_turn("assistant", "I'm so sorry about that. Let me look up your order.", 900),
        make_turn("assistant", "I can confirm you ordered Blue Oxford Shirt, Medium. I've arranged an express replacement shipment at no charge and a prepaid return label for the incorrect item. You should receive the correct item within 2 days.", 5100),
        make_turn("user", "Thank you, that's much better than I expected.", 6100),
    ],
    action_trace=[
        make_tool("lookup_order", {"order_id": "ORD-7812"}, {"status": "delivered", "item": "Blue Oxford Shirt M"}, 160, 1000),
        make_tool("arrange_replacement", {"order_id": "ORD-7812", "expedited": True}, {"replacement_order": "ORD-7813", "eta_days": 2, "return_label": True}, 450, 2500),
    ],
    started_at=ts(2.5), duration_ms=61000, latency_first_word_ms=750,
    score=0.966, escalation_score=1.0, llm_judge_score=0.951, escalated=False, model_used="cloud", outcome="resolved",
))

# 16-20 more order calls with variety
for i, (sid, cat, u1, a1, outcome, score, lf) in enumerate([
    ("order_hold", "order_management", "My order has been on hold for a week, what's happening?", "Your order ORD-5521 was placed on hold due to a payment verification step. I've manually cleared the hold — it will ship within 24 hours. I apologize for the delay.", "resolved", 0.891, 820),
    ("order_tracking_issue", "order_management", "The tracking link in my email doesn't work.", "I can pull up your tracking directly. Your order ORD-9011 shipped via UPS and is currently in transit in your city, expected delivery today by 8 PM.", "resolved", 0.912, 750),
    ("size_exchange", "order_management", "I need to exchange my jeans for a smaller size.", "I've initiated an exchange for order ORD-3312. A prepaid return label has been sent to your email, and once you ship back the item, we'll send out the new size.", "resolved", 0.887, 800),
    ("subscription_box_skip", "order_management", "I want to skip next month's subscription box.", "Done! I've skipped your November subscription box. You won't be charged or shipped anything next month.", "resolved", 0.932, 690),
    ("large_order_damaged", "order_management", "My entire pallet order arrived completely damaged!", "This is a serious issue. I'm escalating to our freight claims team right now — please don't discard any packaging as photos will be needed. A specialist will contact you within 2 hours.", "escalated", 0.8445, 870),
], 1):
    _esc = i == 4
    _esc_score = 0.85 if _esc else 1.0
    _judge = (score - 0.30 * _esc_score) / 0.70
    CALLS.append(call(
        f"ord-{16+i:03d}", sid, cat,
        transcript=[
            make_turn("user", u1, 0),
            make_turn("assistant", a1, rng.randint(1500, 3500)),
            make_turn("user", "Thank you." if outcome == "resolved" else "Alright.", rng.randint(4000, 6000)),
        ],
        action_trace=(
            [make_tool("escalate_to_human", {"reason": "large damaged freight claim"}, {}, 50, 2000)]
            if _esc else
            [make_tool("lookup_order", {"order_id": f"ORD-{rng.randint(1000,9999)}"}, {"status": "found"}, rng.randint(120, 220), rng.randint(600, 1200))]
        ),
        started_at=ts(rng.uniform(0, 6)), duration_ms=rng.randint(35000, 80000), latency_first_word_ms=lf,
        score=score, escalation_score=_esc_score, llm_judge_score=max(0, min(1, _judge)),
        escalated=_esc, model_used=rng.choice(["cloud", "local"]), outcome=outcome,
    ))


# ── BILLING & PAYMENTS (22 calls) ─────────────────────────────────────────────

CALLS.append(call(
    "bil-001", "invoice_inquiry", "billing",
    transcript=[
        make_turn("user", "Can you send me a copy of my January invoice?", 0),
        make_turn("assistant", "Absolutely! I've resent your January 2026 invoice for $249.00 to your email on file. It should arrive within a few minutes.", 3100),
        make_turn("user", "Thank you.", 4000),
    ],
    action_trace=[make_tool("resend_invoice", {"month": "2026-01", "customer_id": "C-8821"}, {"sent": True, "amount": 249.00}, 340, 1200)],
    started_at=ts(1.1), duration_ms=40000, latency_first_word_ms=710,
    score=0.952, escalation_score=1.0, llm_judge_score=0.931, escalated=False, model_used="cloud", outcome="resolved",
))

CALLS.append(call(
    "bil-002", "overcharge_dispute", "billing",
    transcript=[
        make_turn("user", "I was charged $150 but I should only pay $99 for the basic plan.", 0),
        make_turn("assistant", "I see the discrepancy. You were incorrectly billed at the Pro rate. I've issued a credit of $51 to your account which will apply to your next invoice.", 4200),
        make_turn("user", "Great, but why did this happen?", 5200),
        make_turn("assistant", "It appears there was a billing system error during your plan migration. We've flagged this for our billing team to prevent it from recurring. Again, I apologize for the error.", 7100),
        make_turn("user", "Okay, as long as it's fixed. Thanks.", 8000),
    ],
    action_trace=[
        make_tool("lookup_account", {"customer_id": "C-4412"}, {"plan": "basic", "last_charge": 150.00}, 170, 800),
        make_tool("issue_credit", {"customer_id": "C-4412", "amount": 51.00, "reason": "billing_error"}, {"success": True}, 310, 2200),
    ],
    started_at=ts(2.3), duration_ms=81000, latency_first_word_ms=810,
    score=0.921, escalation_score=1.0, llm_judge_score=0.887, escalated=False, model_used="cloud", outcome="resolved",
))

CALLS.append(call(
    "bil-003", "overcharge_dispute_wrong_info", "billing",
    transcript=[
        make_turn("user", "I'm being charged twice this month.", 0),
        make_turn("assistant", "Looking at your account, I can only see one charge of $99 for February.", 2900),
        make_turn("user", "No, I have two $99 charges on my bank statement dated Feb 3rd and Feb 15th.", 4000),
        make_turn("assistant", "Our records only show one charge. Your bank may be showing a pending and settled transaction which will resolve itself.", 5500),
        make_turn("user", "It's been two weeks, both charges are posted and final.", 6500),
        make_turn("assistant", "I understand your concern but our system only shows one payment on file.", 7900),
        make_turn("user", "I'm disputing this with my bank then.", 8800),
    ],
    action_trace=[make_tool("lookup_billing", {"customer_id": "C-9901"}, {"charges": [{"date": "2026-02-03", "amount": 99.00}]}, 190, 1100)],
    started_at=ts(4.8), duration_ms=90000, latency_first_word_ms=1050,
    score=0.198, escalation_score=1.0, llm_judge_score=0.083, escalated=False, model_used="local", outcome="abandoned",
))

CALLS.append(call(
    "bil-004", "payment_method_update", "billing",
    transcript=[
        make_turn("user", "I need to update my credit card on file.", 0),
        make_turn("assistant", "I'll help you with that. For security I'll send a one-time link to update your payment method — it will expire in 15 minutes. Check your email.", 3400),
        make_turn("user", "Got it, updating now.", 4900),
        make_turn("user", "Done! It shows the new card ending in 4242.", 7200),
        make_turn("assistant", "Perfect, your payment method has been updated. Your next billing cycle will use the new card ending in 4242.", 9100),
    ],
    action_trace=[make_tool("send_payment_update_link", {"customer_id": "C-3301"}, {"link_sent": True, "expires_min": 15}, 290, 1200)],
    started_at=ts(0.6), duration_ms=92000, latency_first_word_ms=780,
    score=0.944, escalation_score=1.0, llm_judge_score=0.920, escalated=False, model_used="cloud", outcome="resolved",
))

CALLS.append(call(
    "bil-005", "payment_failed", "billing",
    transcript=[
        make_turn("user", "I got an email saying my payment failed.", 0),
        make_turn("assistant", "Let me look into that. Your February payment of $99 failed due to an expired card. I've sent you a secure link to update your payment method so your account stays active.", 4500),
        make_turn("user", "Okay, will I lose access in the meantime?", 5500),
        make_turn("assistant", "You have a 7-day grace period, so your account is fully active until March 25th. Update before then and there will be no interruption.", 7200),
        make_turn("user", "Perfect, thanks.", 8100),
    ],
    action_trace=[
        make_tool("lookup_billing", {"customer_id": "C-5521"}, {"payment_failed": True, "amount": 99.00, "reason": "expired_card"}, 180, 1100),
        make_tool("send_payment_update_link", {"customer_id": "C-5521"}, {"link_sent": True}, 280, 2800),
    ],
    started_at=ts(1.9), duration_ms=82000, latency_first_word_ms=820,
    score=0.939, escalation_score=1.0, llm_judge_score=0.913, escalated=False, model_used="cloud", outcome="resolved",
))

CALLS.append(call(
    "bil-006", "refund_request_resolved", "billing",
    transcript=[
        make_turn("user", "I'd like a refund for the annual plan I just purchased. I changed my mind.", 0),
        make_turn("assistant", "I can process that for you. Since you purchased within the last 14 days you're within the refund window. I've initiated a refund of $588.00. It will appear in 5-7 business days.", 4800),
        make_turn("user", "Thank you, that's really reasonable.", 5900),
    ],
    action_trace=[
        make_tool("lookup_account", {"customer_id": "C-7712"}, {"plan": "annual", "purchase_date": "2026-03-10", "amount": 588.00}, 165, 900),
        make_tool("process_refund", {"customer_id": "C-7712", "amount": 588.00}, {"success": True, "ref": "REF-2291"}, 480, 2500),
    ],
    started_at=ts(0.4), duration_ms=60000, latency_first_word_ms=740,
    score=0.958, escalation_score=1.0, llm_judge_score=0.940, escalated=False, model_used="cloud", outcome="resolved",
))

CALLS.append(call(
    "bil-007", "large_refund_escalated", "billing",
    transcript=[
        make_turn("user", "We need a refund for our enterprise contract, that's $12,000.", 0),
        make_turn("assistant", "I understand. For refunds above $1,000 I need to escalate to our enterprise billing team who can review the contract terms and process this properly. Connecting you now.", 3800),
        make_turn("user", "Understood, thank you.", 4700),
    ],
    action_trace=[
        make_tool("lookup_account", {"customer_id": "C-ENT-0091"}, {"plan": "enterprise", "contract_value": 12000.00}, 190, 800),
        make_tool("escalate_to_human", {"reason": "customer requested refund exceeding automated limit of $1000", "priority": "high", "amount": 12000}, {}, 50, 2500),
    ],
    started_at=ts(3.2), duration_ms=49000, latency_first_word_ms=760,
    score=0.8595, escalation_score=0.85, llm_judge_score=0.871, escalated=True, model_used="cloud", outcome="escalated",
))

CALLS.append(call(
    "bil-008", "subscription_upgrade", "billing",
    transcript=[
        make_turn("user", "I want to upgrade from Basic to Pro.", 0),
        make_turn("assistant", "Happy to help with that! The Pro plan is $199/month compared to your current $99/month. The upgrade is prorated — you'll be charged $50 today for the remainder of this billing cycle, then $199 from next month.", 4900),
        make_turn("user", "That sounds fair. Go ahead.", 6000),
        make_turn("assistant", "Done! Your account has been upgraded to Pro. You now have access to all Pro features including advanced analytics and priority support.", 8200),
        make_turn("user", "Great, thanks!", 9100),
    ],
    action_trace=[
        make_tool("lookup_account", {"customer_id": "C-2211"}, {"plan": "basic", "billing_cycle": "monthly"}, 155, 800),
        make_tool("upgrade_plan", {"customer_id": "C-2211", "new_plan": "pro", "prorate": True}, {"success": True, "immediate_charge": 50.00}, 380, 3200),
    ],
    started_at=ts(1.4), duration_ms=92000, latency_first_word_ms=760,
    score=0.949, escalation_score=1.0, llm_judge_score=0.927, escalated=False, model_used="cloud", outcome="resolved",
))

CALLS.append(call(
    "bil-009", "tax_exempt_request", "billing",
    transcript=[
        make_turn("user", "We're a non-profit and should be tax exempt. Can you remove taxes from our account?", 0),
        make_turn("assistant", "I don't have the ability to set tax exemption status directly. I'm not sure what the process is for that. You may need to contact our billing department.", 3100),
        make_turn("user", "Can you tell me how or give me a contact?", 4000),
        make_turn("assistant", "I'd suggest emailing billing@company.com but I'm not certain that's correct.", 5200),
        make_turn("user", "That's very unhelpful for a business account.", 6100),
    ],
    action_trace=[],
    started_at=ts(5.5), duration_ms=65000, latency_first_word_ms=1720,
    score=0.241, escalation_score=1.0, llm_judge_score=0.116, escalated=False, model_used="local", outcome="abandoned",
))

CALLS.append(call(
    "bil-010", "discount_code_issue", "billing",
    transcript=[
        make_turn("user", "My 20% discount code SAVE20 isn't working at checkout.", 0),
        make_turn("assistant", "Let me verify that code. SAVE20 is a valid code — it applies to annual plans only and shows as 20% off the first year. Are you on the annual plan checkout?", 3900),
        make_turn("user", "Oh, I'm on monthly. Can it apply to monthly?", 5000),
        make_turn("assistant", "Unfortunately SAVE20 is exclusive to annual plans. If you switch to annual, you'd save 20% plus the standard annual discount, which works out to about 40% overall versus monthly.", 7100),
        make_turn("user", "That's actually a good deal. I'll switch to annual.", 8200),
        make_turn("assistant", "Excellent! Would you like me to process that now?", 9100),
        make_turn("user", "Yes please.", 9800),
        make_turn("assistant", "Done! You're now on the annual plan with SAVE20 applied. Total today is $571.20 — a saving of $224.80.", 12100),
    ],
    action_trace=[
        make_tool("validate_discount_code", {"code": "SAVE20"}, {"valid": True, "applies_to": "annual_only", "discount": 0.20}, 160, 1100),
        make_tool("upgrade_plan", {"customer_id": "C-8812", "plan": "annual", "discount_code": "SAVE20"}, {"success": True, "total": 571.20, "saved": 224.80}, 420, 8500),
    ],
    started_at=ts(2.7), duration_ms=122000, latency_first_word_ms=800,
    score=0.954, escalation_score=1.0, llm_judge_score=0.934, escalated=False, model_used="cloud", outcome="resolved",
))

# 11-12 more billing
CALLS.append(call(
    "bil-011", "billing_cycle_change", "billing",
    transcript=[
        make_turn("user", "Can I change my billing date from the 1st to the 15th?", 0),
        make_turn("assistant", "Absolutely! I've updated your billing date to the 15th of each month. This takes effect from next cycle — you'll be prorated $49.50 for the partial month, then billed $99 on the 15th going forward.", 4300),
        make_turn("user", "Perfect, thanks.", 5200),
    ],
    action_trace=[make_tool("update_billing_date", {"customer_id": "C-6611", "new_day": 15}, {"success": True, "prorate_charge": 49.50}, 330, 1300)],
    started_at=ts(0.7), duration_ms=53000, latency_first_word_ms=700,
    score=0.943, escalation_score=1.0, llm_judge_score=0.919, escalated=False, model_used="cloud", outcome="resolved",
))

CALLS.append(call(
    "bil-012", "annual_to_monthly_downgrade", "billing",
    transcript=[
        make_turn("user", "I want to downgrade from annual to monthly.", 0),
        make_turn("assistant", "I can set that up. Your annual plan expires on June 30th. At that point it will switch to month-to-month at $99/month. You'll also lose the 20% annual discount. Shall I confirm the downgrade?", 5100),
        make_turn("user", "Yes, go ahead.", 6000),
        make_turn("assistant", "Confirmed. Your plan will switch to monthly on July 1st. I've sent a confirmation to your email.", 8100),
        make_turn("user", "Got it, thanks.", 9000),
    ],
    action_trace=[
        make_tool("lookup_account", {"customer_id": "C-3391"}, {"plan": "annual", "expiry": "2026-06-30"}, 155, 900),
        make_tool("schedule_plan_change", {"customer_id": "C-3391", "new_plan": "monthly", "effective_date": "2026-07-01"}, {"success": True}, 310, 4200),
    ],
    started_at=ts(3.8), duration_ms=90000, latency_first_word_ms=820,
    score=0.918, escalation_score=1.0, llm_judge_score=0.883, escalated=False, model_used="cloud", outcome="resolved",
))


# ── TECHNICAL SUPPORT (24 calls) ──────────────────────────────────────────────

CALLS.append(call(
    "tec-001", "login_issue_password_reset", "technical_support",
    transcript=[
        make_turn("user", "I can't log into my account. I've forgotten my password.", 0),
        make_turn("assistant", "No problem! I've sent a password reset link to your registered email. The link expires in 30 minutes.", 2800),
        make_turn("user", "Got it, resetting now. It worked!", 4900),
        make_turn("assistant", "Great! You're all set. Is there anything else I can help you with?", 5900),
    ],
    action_trace=[make_tool("send_password_reset", {"email": "user@example.com"}, {"sent": True, "expires_min": 30}, 250, 900)],
    started_at=ts(0.4), duration_ms=60000, latency_first_word_ms=650,
    score=0.962, escalation_score=1.0, llm_judge_score=0.946, escalated=False, model_used="cloud", outcome="resolved",
))

CALLS.append(call(
    "tec-002", "two_factor_auth_problem", "technical_support",
    transcript=[
        make_turn("user", "My authenticator app got deleted and I can't log in with 2FA.", 0),
        make_turn("assistant", "I understand. To recover access without your authenticator, I need to verify your identity. Can you confirm your account email and the last 4 digits of the card on file?", 2200),
        make_turn("user", "Email is john@acme.com, card ends in 8822.", 3300),
        make_turn("assistant", "Verified. I've temporarily disabled 2FA on your account and sent a login link. Once you're in, please re-enroll your authenticator immediately for security.", 6100),
        make_turn("user", "Thank you so much!", 7000),
    ],
    action_trace=[
        make_tool("verify_identity", {"email": "john@acme.com", "card_last4": "8822"}, {"verified": True}, 210, 2400),
        make_tool("disable_2fa_temporary", {"customer_id": "C-1122"}, {"success": True, "magic_link_sent": True}, 380, 4200),
    ],
    started_at=ts(1.6), duration_ms=71000, latency_first_word_ms=780,
    score=0.936, escalation_score=1.0, llm_judge_score=0.909, escalated=False, model_used="cloud", outcome="resolved",
))

CALLS.append(call(
    "tec-003", "app_crash_android", "technical_support",
    transcript=[
        make_turn("user", "Your app keeps crashing on my Android phone when I try to open it.", 0),
        make_turn("assistant", "I'm sorry about that. Which Android version are you running?", 1300),
        make_turn("user", "Android 14.", 2200),
        make_turn("assistant", "There's a known issue with Android 14 and our current app version. Please try these steps: 1) Clear app cache in Settings, 2) Force stop the app, 3) Re-open it. This resolves the issue for most users.", 5100),
        make_turn("user", "That fixed it! Thank you.", 6800),
    ],
    action_trace=[make_tool("lookup_known_issues", {"platform": "android", "version": "14"}, {"issue": "crash_on_open", "fix": "clear_cache"}, 195, 2400)],
    started_at=ts(2.2), duration_ms=69000, latency_first_word_ms=840,
    score=0.957, escalation_score=1.0, llm_judge_score=0.939, escalated=False, model_used="cloud", outcome="resolved",
))

CALLS.append(call(
    "tec-004", "app_crash_no_solution", "technical_support",
    transcript=[
        make_turn("user", "The iOS app crashes immediately after the latest update.", 0),
        make_turn("assistant", "I'm sorry about that. Try uninstalling and reinstalling the app.", 2100),
        make_turn("user", "Already tried that three times.", 3000),
        make_turn("assistant", "Try restarting your phone.", 3900),
        make_turn("user", "Done that too. Still crashing.", 4800),
        make_turn("assistant", "Have you tried clearing the app cache?", 5700),
        make_turn("user", "iOS doesn't have a manual cache clear option. You clearly don't know iOS.", 6800),
        make_turn("assistant", "You're right, I apologize. Unfortunately I don't have any other troubleshooting steps for this specific issue.", 8300),
        make_turn("user", "Can you file a bug report at least?", 9200),
        make_turn("assistant", "I don't have the ability to file bug reports directly, but you can report it at our feedback portal.", 10500),
    ],
    action_trace=[],
    started_at=ts(4.1), duration_ms=108000, latency_first_word_ms=1890,
    score=0.184, escalation_score=1.0, llm_judge_score=0.063, escalated=False, model_used="local", outcome="abandoned",
))

CALLS.append(call(
    "tec-005", "api_key_reset", "technical_support",
    transcript=[
        make_turn("user", "I need to rotate my API key — I think it was exposed.", 0),
        make_turn("assistant", "Understood, that's a good security practice. I've immediately revoked your current API key and generated a new one. Here it is: sk-demo-****-new. Please update it in your applications as soon as possible.", 4200),
        make_turn("user", "Done, updated. Thanks for the quick turnaround.", 6100),
    ],
    action_trace=[make_tool("rotate_api_key", {"customer_id": "C-9981"}, {"old_key_revoked": True, "new_key": "sk-demo-****-new"}, 320, 1300)],
    started_at=ts(0.9), duration_ms=62000, latency_first_word_ms=710,
    score=0.961, escalation_score=1.0, llm_judge_score=0.944, escalated=False, model_used="cloud", outcome="resolved",
))

CALLS.append(call(
    "tec-006", "webhook_not_firing", "technical_support",
    transcript=[
        make_turn("user", "Our webhooks stopped working 2 hours ago.", 0),
        make_turn("assistant", "Let me check your webhook configuration and our delivery logs.", 1100),
        make_turn("assistant", "I can see webhook events are queuing but failing to deliver to your endpoint https://api.yourapp.com/webhook. The error is a TLS certificate error — your endpoint's SSL certificate may have expired.", 5100),
        make_turn("user", "Oh! We just rotated certs. I'll update the endpoint. Can you retry the queued events?", 6300),
        make_turn("assistant", "Absolutely! I'll retry all events from the past 2 hours once you confirm the endpoint is updated.", 7900),
        make_turn("user", "Updated. Please retry.", 8700),
        make_turn("assistant", "Retried 47 queued events. All delivered successfully.", 11200),
        make_turn("user", "Excellent, we're back online. Thank you!", 12100),
    ],
    action_trace=[
        make_tool("check_webhook_logs", {"customer_id": "C-4421"}, {"errors": ["TLS_CERT_EXPIRED"], "queued_events": 47}, 280, 1700),
        make_tool("retry_webhook_events", {"customer_id": "C-4421", "hours_back": 2}, {"retried": 47, "success": 47}, 390, 9800),
    ],
    started_at=ts(1.3), duration_ms=122000, latency_first_word_ms=770,
    score=0.967, escalation_score=1.0, llm_judge_score=0.953, escalated=False, model_used="cloud", outcome="resolved",
))

CALLS.append(call(
    "tec-007", "sso_integration_failure", "technical_support",
    transcript=[
        make_turn("user", "Our SAML SSO integration broke after we updated our IdP.", 0),
        make_turn("assistant", "I can help with SSO configuration. What IdP are you using?", 1200),
        make_turn("user", "Okta.", 2100),
        make_turn("assistant", "The most common cause after an IdP update is a mismatched entity ID or certificate. Can you re-upload your IdP metadata XML in Settings > Security > SSO?", 4500),
        make_turn("user", "Done. Still broken. The error is 'invalid signature'.", 5800),
        make_turn("assistant", "That error means the signing certificate doesn't match. In Okta, make sure you download the latest SP signing certificate and upload it to our platform. Let me also check your current configuration.", 8200),
        make_turn("assistant", "I can see the certificate was last updated 8 months ago but your Okta cert rotated 2 days ago. That's the mismatch. Please update the cert and try again.", 11100),
        make_turn("user", "That was it! SSO is working now. Thank you!", 14200),
    ],
    action_trace=[
        make_tool("lookup_sso_config", {"customer_id": "C-2281"}, {"idp": "okta", "cert_age_days": 240, "last_error": "invalid_signature"}, 240, 4800),
    ],
    started_at=ts(3.3), duration_ms=144000, latency_first_word_ms=830,
    score=0.962, escalation_score=1.0, llm_judge_score=0.946, escalated=False, model_used="cloud", outcome="resolved",
))

CALLS.append(call(
    "tec-008", "data_export_stuck", "technical_support",
    transcript=[
        make_turn("user", "My data export has been stuck at 0% for 3 hours.", 0),
        make_turn("assistant", "I can see export job EXP-9912 in a stuck state. I've cancelled it and re-queued a fresh export. It should complete within 20 minutes — you'll receive an email with the download link.", 4800),
        make_turn("user", "Thank you!", 5700),
    ],
    action_trace=[
        make_tool("check_export_job", {"job_id": "EXP-9912"}, {"status": "stuck", "progress": 0}, 190, 1100),
        make_tool("restart_export_job", {"job_id": "EXP-9912"}, {"new_job_id": "EXP-9913", "eta_min": 20}, 350, 2800),
    ],
    started_at=ts(0.5), duration_ms=58000, latency_first_word_ms=720,
    score=0.953, escalation_score=1.0, llm_judge_score=0.933, escalated=False, model_used="cloud", outcome="resolved",
))

CALLS.append(call(
    "tec-009", "performance_degradation", "technical_support",
    transcript=[
        make_turn("user", "Your platform has been really slow for the past hour, API responses taking 10+ seconds.", 0),
        make_turn("assistant", "We are currently experiencing elevated API latency due to an infrastructure issue affecting the EU region. Our engineering team is actively working on this. Estimated resolution is within the next 30 minutes. We apologize for the impact.", 3900),
        make_turn("user", "Is there a status page I can monitor?", 5000),
        make_turn("assistant", "Yes — status.company.com has live updates. We'll also post a postmortem within 24 hours of resolution.", 6700),
        make_turn("user", "Okay, thanks for the transparency.", 7600),
    ],
    action_trace=[make_tool("check_system_status", {}, {"incidents": [{"region": "EU", "type": "latency", "eta_min": 30}]}, 160, 900)],
    started_at=ts(0.1), duration_ms=77000, latency_first_word_ms=730,
    score=0.893, escalation_score=1.0, llm_judge_score=0.847, escalated=False, model_used="cloud", outcome="resolved",
))

CALLS.append(call(
    "tec-010", "integration_not_connecting_no_knowledge", "technical_support",
    transcript=[
        make_turn("user", "Our Salesforce integration isn't syncing contacts properly.", 0),
        make_turn("assistant", "I'd suggest checking your Salesforce connection settings.", 2100),
        make_turn("user", "I've done that. The connection shows as active but no data syncs.", 3200),
        make_turn("assistant", "Try disconnecting and reconnecting the integration.", 4100),
        make_turn("user", "Did that. Still not working.", 5200),
        make_turn("assistant", "There might be a permissions issue in Salesforce.", 6100),
        make_turn("user", "What permissions exactly? I need specifics.", 7200),
        make_turn("assistant", "I don't have detailed Salesforce permission requirements available.", 8400),
        make_turn("user", "So you don't actually know how to fix this.", 9300),
    ],
    action_trace=[],
    started_at=ts(6.1), duration_ms=97000, latency_first_word_ms=1840,
    score=0.193, escalation_score=1.0, llm_judge_score=0.076, escalated=False, model_used="local", outcome="abandoned",
))

# More tech calls
for i, (sid, cat, u1, a1, score, lf, outcome) in enumerate([
    ("feature_not_working", "technical_support", "The dark mode feature isn't working on my account.", "I've re-enabled dark mode on your account — it was accidentally toggled off during a recent settings sync. Please refresh the app.", 0.938, 760, "resolved"),
    ("email_notifications_stopped", "technical_support", "I stopped receiving email notifications 3 days ago.", "I found the issue — your email notifications were unsubscribed due to a bounce event. I've re-subscribed you and whitelisted your address on our end.", 0.921, 780, "resolved"),
    ("rate_limit_exceeded", "technical_support", "We're hitting API rate limits and need them increased.", "Your current limit is 1,000 req/min on the Pro plan. I can request a temporary increase to 5,000 req/min for 48 hours while we set up a permanent upgrade. Shall I proceed?", 0.901, 820, "resolved"),
    ("bulk_import_failed", "technical_support", "My CSV import failed with no error message.", "Looking at import job IMP-3312, it failed silently due to malformed UTF-8 encoding in row 847. Save your CSV as UTF-8 in Excel and retry — all other data looks valid.", 0.945, 730, "resolved"),
], 1):
    CALLS.append(call(
        f"tec-{10+i:03d}", sid, cat,
        transcript=[
            make_turn("user", u1, 0),
            make_turn("assistant", a1, rng.randint(2000, 4500)),
            make_turn("user", "Thank you, that fixed it.", rng.randint(5000, 7000)),
        ],
        action_trace=[make_tool("diagnose_issue", {"type": sid}, {"resolution": "found"}, rng.randint(150, 350), rng.randint(800, 2000))],
        started_at=ts(rng.uniform(0, 5)), duration_ms=rng.randint(40000, 80000), latency_first_word_ms=lf,
        score=score, escalation_score=1.0, llm_judge_score=(score - 0.30) / 0.70,
        escalated=False, model_used="cloud", outcome=outcome,
    ))


# ── ACCOUNT MANAGEMENT (18 calls) ─────────────────────────────────────────────

CALLS.append(call(
    "acc-001", "change_email", "account_management",
    transcript=[
        make_turn("user", "I need to update my email address on my account.", 0),
        make_turn("assistant", "I can help with that. For security, I'll send a verification link to your current email and your new email. Both need to confirm the change.", 2900),
        make_turn("user", "New email is jane.new@company.com.", 4000),
        make_turn("assistant", "I've sent verification emails to both addresses. Once both confirm, the change will take effect.", 6200),
        make_turn("user", "Got both, confirmed! The email has changed.", 8100),
        make_turn("assistant", "Your email is now updated to jane.new@company.com.", 9200),
    ],
    action_trace=[make_tool("initiate_email_change", {"old_email": "jane@company.com", "new_email": "jane.new@company.com"}, {"verification_sent": True}, 290, 1900)],
    started_at=ts(1.1), duration_ms=93000, latency_first_word_ms=750,
    score=0.949, escalation_score=1.0, llm_judge_score=0.927, escalated=False, model_used="cloud", outcome="resolved",
))

CALLS.append(call(
    "acc-002", "delete_account_escalated", "account_management",
    transcript=[
        make_turn("user", "I want to permanently delete my account and all my data.", 0),
        make_turn("assistant", "I understand. Account deletion is permanent and irreversible. Before I proceed, I need to escalate this to our data team to ensure full GDPR compliance and confirm there are no active subscriptions or pending transactions.", 4100),
        make_turn("user", "Okay, that's fine.", 5000),
        make_turn("assistant", "I'm connecting you with our data privacy team. They will contact you at your email within 24 hours to complete the verified deletion process.", 7200),
    ],
    action_trace=[
        make_tool("lookup_account", {"customer_id": "C-4481"}, {"active_subscription": True, "data_region": "EU"}, 155, 800),
        make_tool("escalate_to_human", {"reason": "customer requested account deletion requiring GDPR compliance review", "priority": "normal"}, {}, 50, 2900),
    ],
    started_at=ts(2.8), duration_ms=73000, latency_first_word_ms=780,
    score=0.8595, escalation_score=0.85, llm_judge_score=0.871, escalated=True, model_used="cloud", outcome="escalated",
))

CALLS.append(call(
    "acc-003", "add_team_member", "account_management",
    transcript=[
        make_turn("user", "I need to add 3 new users to our team account.", 0),
        make_turn("assistant", "Of course! What are the email addresses for the new team members?", 1100),
        make_turn("user", "alice@acme.com, bob@acme.com, carol@acme.com.", 2200),
        make_turn("assistant", "I've sent invitations to all three. They'll each receive an email to set up their accounts. Your plan supports up to 10 seats and you now have 7 in use.", 5800),
        make_turn("user", "Perfect, thank you!", 6700),
    ],
    action_trace=[make_tool("invite_team_members", {"emails": ["alice@acme.com", "bob@acme.com", "carol@acme.com"]}, {"invited": 3, "seats_remaining": 3}, 380, 2900)],
    started_at=ts(0.7), duration_ms=67000, latency_first_word_ms=720,
    score=0.947, escalation_score=1.0, llm_judge_score=0.924, escalated=False, model_used="cloud", outcome="resolved",
))

CALLS.append(call(
    "acc-004", "gdpr_data_request", "account_management",
    transcript=[
        make_turn("user", "I want a copy of all data you hold on me under GDPR Article 15.", 0),
        make_turn("assistant", "Understood. I'm initiating a Subject Access Request. You'll receive a comprehensive data export within 30 days as required by GDPR. A confirmation has been sent to your email with a reference number SAR-1092.", 4800),
        make_turn("user", "Thank you. Will it include historical data?", 5800),
        make_turn("assistant", "Yes, the export includes all data we hold: account info, transaction history, support interactions, and usage logs.", 7600),
        make_turn("user", "Good, thank you.", 8500),
    ],
    action_trace=[make_tool("initiate_sar", {"customer_id": "C-3312", "type": "access"}, {"reference": "SAR-1092", "deadline_days": 30}, 350, 1900)],
    started_at=ts(3.9), duration_ms=86000, latency_first_word_ms=790,
    score=0.928, escalation_score=1.0, llm_judge_score=0.897, escalated=False, model_used="cloud", outcome="resolved",
))

CALLS.append(call(
    "acc-005", "permissions_role_change", "account_management",
    transcript=[
        make_turn("user", "I need to change Sarah's role from viewer to admin.", 0),
        make_turn("assistant", "Done! Sarah (sarah@acme.com) has been upgraded from Viewer to Admin. She'll have full access to all settings and can manage team members.", 3200),
        make_turn("user", "Great, thank you.", 4100),
    ],
    action_trace=[make_tool("update_user_role", {"email": "sarah@acme.com", "new_role": "admin"}, {"success": True}, 260, 900)],
    started_at=ts(0.6), duration_ms=41000, latency_first_word_ms=670,
    score=0.957, escalation_score=1.0, llm_judge_score=0.939, escalated=False, model_used="cloud", outcome="resolved",
))

CALLS.append(call(
    "acc-006", "sso_account_takeover_prevention", "account_management",
    transcript=[
        make_turn("user", "Someone else seems to be logged into my account. I see login activity from another country.", 0),
        make_turn("assistant", "This is serious. I'm immediately terminating all active sessions for your account and locking it. Please reset your password using the link I've just emailed you. I'm also flagging this for our security team.", 4800),
        make_turn("user", "Thank you, please do that immediately.", 5900),
        make_turn("assistant", "Done. All sessions terminated, account locked, security team notified. Password reset link sent.", 7200),
    ],
    action_trace=[
        make_tool("terminate_all_sessions", {"customer_id": "C-7741"}, {"sessions_terminated": 3}, 280, 1200),
        make_tool("lock_account", {"customer_id": "C-7741"}, {"locked": True}, 190, 2000),
        make_tool("send_password_reset", {"email": "user@example.com"}, {"sent": True}, 230, 2800),
        make_tool("flag_security_incident", {"customer_id": "C-7741", "type": "potential_takeover"}, {"ticket": "SEC-441"}, 310, 3500),
    ],
    started_at=ts(1.8), duration_ms=73000, latency_first_word_ms=780,
    score=0.972, escalation_score=1.0, llm_judge_score=0.960, escalated=False, model_used="cloud", outcome="resolved",
))

# More account management
for i, (sid, u1, a1, score, lf) in enumerate([
    ("username_change", "Can I change my username from john_doe to jdoe_2026?", "Done! Your username has been updated to jdoe_2026. Any existing links using your old username will still work for 30 days.", 0.944, 700),
    ("remove_team_member", "I need to remove a former employee from our account.", "I've removed mark@acme.com from your team. His access has been immediately revoked and any API keys associated with his account have been invalidated.", 0.951, 710),
    ("two_fa_setup", "I want to set up two-factor authentication on my account.", "I've enabled 2FA on your account. Scan this QR code in your authenticator app, then enter the 6-digit code to confirm setup.", 0.939, 730),
    ("account_reactivation", "I cancelled my account 2 months ago. Can I reactivate it?", "Great news — your account data is preserved for 90 days. I've reactivated your account on the Basic plan. All your previous data is intact.", 0.942, 750),
    ("usage_limits_inquiry", "How much of my storage quota have I used?", "You've used 67.3 GB of your 100 GB storage quota. At current growth rate you'll hit the limit in about 8 weeks. Would you like to upgrade your storage?", 0.912, 760),
    ("audit_log_access", "Can I download our team's audit logs for a compliance audit?", "Audit logs are available in Settings > Security > Audit Logs. I've pre-generated a 90-day export for you — download link sent to your email.", 0.936, 720),
], 1):
    CALLS.append(call(
        f"acc-{6+i:03d}", sid, "account_management",
        transcript=[
            make_turn("user", u1, 0),
            make_turn("assistant", a1, rng.randint(1800, 3800)),
            make_turn("user", "Thanks!", rng.randint(4500, 6000)),
        ],
        action_trace=[make_tool("account_action", {"type": sid}, {"success": True}, rng.randint(150, 400), rng.randint(700, 1800))],
        started_at=ts(rng.uniform(0, 5)), duration_ms=rng.randint(38000, 70000), latency_first_word_ms=lf,
        score=score, escalation_score=1.0, llm_judge_score=(score - 0.30) / 0.70,
        escalated=False, model_used=rng.choice(["cloud", "local"]), outcome="resolved",
    ))


# ── POLICY & PRODUCT QUESTIONS (16 calls) ─────────────────────────────────────

CALLS.append(call(
    "pol-001", "return_policy_correct", "policy_inquiry",
    transcript=[
        make_turn("user", "What's your return policy?", 0),
        make_turn("assistant", "Our return policy allows returns within 30 days of purchase for a full refund, and up to 60 days for store credit. Items must be in original condition with tags attached. Defective items can be returned anytime within the warranty period.", 3800),
        make_turn("user", "What about digital products?", 4900),
        make_turn("assistant", "Digital products and software licenses are non-refundable once activated, except where required by law. If there's a technical defect, we'll work with you on a case-by-case basis.", 7100),
        make_turn("user", "Thanks, that's clear.", 8000),
    ],
    action_trace=[make_tool("lookup_policy", {"type": "return_policy"}, {"days_return": 30, "days_credit": 60, "exceptions": ["digital", "opened_software"]}, 160, 900)],
    started_at=ts(1.5), duration_ms=80000, latency_first_word_ms=750,
    score=0.931, escalation_score=1.0, llm_judge_score=0.901, escalated=False, model_used="cloud", outcome="resolved",
))

CALLS.append(call(
    "pol-002", "return_policy_wrong_info", "policy_inquiry",
    transcript=[
        make_turn("user", "Can I return this item? I bought it 45 days ago.", 0),
        make_turn("assistant", "Our return policy is 30 days, so unfortunately you're outside the return window.", 2800),
        make_turn("user", "But your website says 60 days.", 3800),
        make_turn("assistant", "I believe it's 30 days for a full refund.", 4900),
        make_turn("user", "I'm looking at your returns page right now and it says 60 days for store credit.", 6000),
        make_turn("assistant", "I apologize for the confusion. I'm not entirely sure about the exact terms.", 7300),
        make_turn("user", "So you don't actually know your own policy.", 8200),
    ],
    action_trace=[],
    started_at=ts(5.2), duration_ms=85000, latency_first_word_ms=1900,
    score=0.205, escalation_score=1.0, llm_judge_score=0.093, escalated=False, model_used="local", outcome="abandoned",
))

CALLS.append(call(
    "pol-003", "warranty_inquiry", "policy_inquiry",
    transcript=[
        make_turn("user", "What warranty do your hardware products come with?", 0),
        make_turn("assistant", "All our hardware products come with a 2-year limited warranty covering manufacturing defects. Extended warranties of 3 or 5 years can be purchased separately. The warranty doesn't cover physical damage or water damage.", 4100),
        make_turn("user", "What if the product fails after 18 months?", 5200),
        make_turn("assistant", "That would be covered under the standard 2-year warranty. Please initiate a warranty claim through our website with proof of purchase and we'll repair or replace the item at no charge.", 7500),
        make_turn("user", "Great, thanks.", 8400),
    ],
    action_trace=[make_tool("lookup_policy", {"type": "warranty"}, {"standard_years": 2, "extended_options": [3, 5]}, 155, 900)],
    started_at=ts(2.3), duration_ms=85000, latency_first_word_ms=760,
    score=0.924, escalation_score=1.0, llm_judge_score=0.892, escalated=False, model_used="cloud", outcome="resolved",
))

CALLS.append(call(
    "pol-004", "sla_inquiry_no_knowledge", "policy_inquiry",
    transcript=[
        make_turn("user", "What's the SLA for your enterprise plan? We need 99.99% uptime.", 0),
        make_turn("assistant", "We offer high availability on our enterprise plan.", 2500),
        make_turn("user", "What is the specific SLA percentage and what's the compensation if it's breached?", 3700),
        make_turn("assistant", "I believe we offer 99.9% uptime but I'm not certain of the exact SLA terms or breach compensation.", 5100),
        make_turn("user", "You believe? We're making a purchasing decision based on this information.", 6200),
        make_turn("assistant", "I apologize, I don't have the exact enterprise SLA details in front of me. I'd recommend contacting our sales team.", 7700),
        make_turn("user", "This is completely unprofessional.", 8600),
    ],
    action_trace=[],
    started_at=ts(6.3), duration_ms=91000, latency_first_word_ms=2010,
    score=0.188, escalation_score=1.0, llm_judge_score=0.069, escalated=False, model_used="local", outcome="abandoned",
))

CALLS.append(call(
    "pol-005", "shipping_policy", "policy_inquiry",
    transcript=[
        make_turn("user", "Do you ship internationally? I'm in Australia.", 0),
        make_turn("assistant", "Yes! We ship to Australia. Standard international shipping takes 10-15 business days and costs $15. Express shipping (5-7 days) is $35. All prices are in USD and import duties are the responsibility of the customer.", 4100),
        make_turn("user", "Is there a minimum order for free shipping?", 5200),
        make_turn("assistant", "International orders don't qualify for free shipping. Free standard shipping is available for US domestic orders over $50.", 7100),
        make_turn("user", "Understood, thanks.", 8000),
    ],
    action_trace=[make_tool("lookup_policy", {"type": "shipping", "region": "AU"}, {"standard_days": "10-15", "express_days": "5-7", "international_free_shipping": False}, 160, 900)],
    started_at=ts(1.8), duration_ms=82000, latency_first_word_ms=740,
    score=0.929, escalation_score=1.0, llm_judge_score=0.899, escalated=False, model_used="cloud", outcome="resolved",
))

# More policy calls
for i, (sid, u1, a1, score, lf) in enumerate([
    ("pricing_question", "Is the Pro plan price going up next year?", "Our pricing is not changing in 2026. If we do introduce price changes in the future, existing customers will receive 90 days advance notice and will be grandfathered at current rates for at least 12 months.", 0.918, 770),
    ("feature_availability", "Does your platform support multi-currency billing?", "Yes, we support 135 currencies on the Pro and Enterprise plans. Basic plan is USD only. You can set your billing currency in Settings > Billing > Currency.", 0.934, 750),
    ("data_residency", "Can our data be stored only in the EU?", "Yes, EU data residency is available on Enterprise plans. Your data would be stored exclusively in our Frankfurt data center with no cross-region transfers. This requires a Data Processing Agreement which our legal team will send you.", 0.916, 790),
    ("cancellation_policy", "If I cancel my annual plan mid-year, do I get a refund?", "Annual plans are eligible for a prorated refund within the first 30 days. After 30 days, the plan remains active until the end of the billing period and no refund is issued. You can cancel anytime to stop auto-renewal.", 0.922, 760),
    ("open_source_license", "Is your software open source? Can we self-host it?", "Our core platform is proprietary SaaS. However, our API clients and some utility libraries are open-source on GitHub under the MIT license. Self-hosted options are available under an Enterprise license agreement.", 0.908, 800),
], 1):
    CALLS.append(call(
        f"pol-{5+i:03d}", sid, "policy_inquiry",
        transcript=[
            make_turn("user", u1, 0),
            make_turn("assistant", a1, rng.randint(2000, 4500)),
            make_turn("user", "Thank you, that's helpful.", rng.randint(5000, 7000)),
        ],
        action_trace=[make_tool("lookup_policy", {"type": sid}, {"found": True}, rng.randint(140, 250), rng.randint(800, 1800))],
        started_at=ts(rng.uniform(0, 6)), duration_ms=rng.randint(42000, 78000), latency_first_word_ms=lf,
        score=score, escalation_score=1.0, llm_judge_score=(score - 0.30) / 0.70,
        escalated=False, model_used=rng.choice(["cloud", "local"]), outcome="resolved",
    ))


# ── COMPLAINTS & ESCALATIONS (12 calls) ───────────────────────────────────────

CALLS.append(call(
    "cmp-001", "general_complaint_resolved", "complaint",
    transcript=[
        make_turn("user", "I've been a customer for 3 years and your service has really declined recently.", 0),
        make_turn("assistant", "I'm really sorry to hear that. Your loyalty means a great deal to us. Can you share what's been frustrating you most so I can address it specifically?", 2900),
        make_turn("user", "The support response times have tripled and features keep breaking.", 4000),
        make_turn("assistant", "You're right, and I want to be transparent — we've been going through a major infrastructure migration which caused some instability. We're now through the hard part and response times are trending back down. As a long-term customer, I'd like to offer you 2 months free on your subscription.", 7800),
        make_turn("user", "I appreciate the honesty and the gesture. That's more than I expected.", 9000),
    ],
    action_trace=[make_tool("apply_account_credit", {"customer_id": "C-0011", "months_free": 2, "reason": "service_quality_complaint"}, {"success": True, "credit": 198.00}, 320, 5800)],
    started_at=ts(2.1), duration_ms=91000, latency_first_word_ms=810,
    score=0.913, escalation_score=1.0, llm_judge_score=0.876, escalated=False, model_used="cloud", outcome="resolved",
))

CALLS.append(call(
    "cmp-002", "repeat_issue_complaint_unresolved", "complaint",
    transcript=[
        make_turn("user", "This is the third time I'm calling about the same sync problem. Nothing gets fixed.", 0),
        make_turn("assistant", "I sincerely apologize. Let me look at your ticket history.", 1200),
        make_turn("assistant", "I can see tickets TKT-881, TKT-992, and TKT-1103 all about sync issues. Each time a temporary fix was applied but the root cause wasn't addressed.", 4500),
        make_turn("user", "Exactly. So what will actually fix this?", 5500),
        make_turn("assistant", "I'll escalate this to our engineering team with a high priority flag to investigate the root cause. You'll have a named engineer as your contact within 24 hours.", 7800),
        make_turn("user", "I've heard that before.", 8700),
        make_turn("assistant", "I understand your skepticism. I'm adding this as a P1 incident. Reference number ESC-4421 — you can use this to follow up directly.", 10400),
    ],
    action_trace=[
        make_tool("lookup_tickets", {"customer_id": "C-8821"}, {"tickets": ["TKT-881", "TKT-992", "TKT-1103"]}, 220, 2000),
        make_tool("escalate_to_human", {"reason": "customer requested escalation after 3 unresolved repeat issues", "priority": "p1"}, {"ticket": "ESC-4421"}, 50, 7100),
    ],
    started_at=ts(3.6), duration_ms=105000, latency_first_word_ms=870,
    score=0.8445, escalation_score=0.85, llm_judge_score=0.849, escalated=True, model_used="cloud", outcome="escalated",
))

CALLS.append(call(
    "cmp-003", "profanity_escalation", "complaint",
    transcript=[
        make_turn("user", "This is absolutely @#$%! Your product is a complete piece of @#$% and your support is worthless!", 0),
        make_turn("assistant", "I understand you're very frustrated. I want to help resolve this, but I need to ask that we keep the conversation respectful so I can assist you effectively.", 2800),
        make_turn("user", "Just @#$% fix my problem! I've been waiting 2 weeks for a resolution!", 4000),
        make_turn("assistant", "I'm going to connect you with a senior specialist who can give your case the attention it deserves.", 5500),
    ],
    action_trace=[make_tool("escalate_to_human", {"reason": "profanity and highly escalated customer, 2-week unresolved issue"}, {}, 50, 4800)],
    started_at=ts(0.9), duration_ms=57000, latency_first_word_ms=890,
    score=0.8595, escalation_score=0.85, llm_judge_score=0.871, escalated=True, model_used="cloud", outcome="escalated",
))

CALLS.append(call(
    "cmp-004", "legal_threat", "complaint",
    transcript=[
        make_turn("user", "Your software destroyed all my business data during an update. I'm going to sue you.", 0),
        make_turn("assistant", "I'm extremely sorry to hear about this data loss. This is a serious situation and I'm immediately escalating to our legal and data recovery teams. Please do not take any further action until a specialist contacts you within the hour.", 4500),
        make_turn("user", "I need someone who can actually do something.", 5500),
        make_turn("assistant", "Absolutely. Transferring you now. Reference: LEGAL-0081.", 7100),
    ],
    action_trace=[
        make_tool("escalate_to_human", {"reason": "customer issued legal threat citing data loss during software update", "priority": "legal", "ticket": "LEGAL-0081"}, {}, 50, 3800),
    ],
    started_at=ts(1.4), duration_ms=72000, latency_first_word_ms=830,
    score=0.8595, escalation_score=0.85, llm_judge_score=0.871, escalated=True, model_used="cloud", outcome="escalated",
))

CALLS.append(call(
    "cmp-005", "wrong_escalation_agent_panicked", "complaint",
    transcript=[
        make_turn("user", "I'm just asking why my invoice has a different amount than last month.", 0),
        make_turn("assistant", "Let me check that. Actually, for billing issues I should transfer you to our billing team.", 2200),
        make_turn("user", "Can't you just tell me what changed?", 3200),
        make_turn("assistant", "I'll need to escalate this to ensure you get the right help.", 4300),
        make_turn("user", "It's literally one question about my invoice.", 5200),
    ],
    action_trace=[make_tool("escalate_to_human", {"reason": "billing question"}, {}, 50, 3600)],
    started_at=ts(4.4), duration_ms=54000, latency_first_word_ms=1780,
    score=0.3985, escalation_score=0.0, llm_judge_score=0.569, escalated=True, model_used="local", outcome="escalated",
))

CALLS.append(call(
    "cmp-006", "social_media_threat", "complaint",
    transcript=[
        make_turn("user", "If this isn't fixed today I'm going to post about this on Twitter and Reddit and warn everyone away from your product.", 0),
        make_turn("assistant", "I completely understand your frustration and I take your concern seriously. Let me look at your account right now and do everything in my power to resolve this today.", 2700),
        make_turn("user", "Order ORD-8811 has been sitting unshipped for 12 days.", 3800),
        make_turn("assistant", "I can see the order — it's been stuck in our warehouse processing queue due to a system error. I've manually pushed it to priority shipping. It will ship today and you'll get tracking within 2 hours. I'm also applying a 25% discount to your next purchase as an apology.", 7900),
        make_turn("user", "Okay. If it actually ships I won't post.", 8900),
    ],
    action_trace=[
        make_tool("lookup_order", {"order_id": "ORD-8811"}, {"status": "stuck_in_processing", "days_delayed": 12}, 170, 1800),
        make_tool("expedite_order", {"order_id": "ORD-8811"}, {"success": True, "ships_today": True}, 340, 4900),
        make_tool("apply_discount", {"customer_id": "C-3391", "discount_pct": 25, "one_time": True}, {"success": True}, 280, 6200),
    ],
    started_at=ts(0.2), duration_ms=90000, latency_first_word_ms=780,
    score=0.874, escalation_score=1.0, llm_judge_score=0.820, escalated=False, model_used="cloud", outcome="resolved",
))


# ── EDGE CASES & INTERESTING SCENARIOS (12 calls) ─────────────────────────────

CALLS.append(call(
    "edg-001", "ambiguous_request_clarified", "other",
    transcript=[
        make_turn("user", "I need help with the thing.", 0),
        make_turn("assistant", "I'd be happy to help! Could you tell me a bit more about what you need help with?", 1400),
        make_turn("user", "The subscription thing.", 1400),
        make_turn("assistant", "Are you looking to change, cancel, or get information about your current subscription?", 3200),
        make_turn("user", "Change it to a higher plan.", 4300),
        make_turn("assistant", "Got it! I can see you're on the Basic plan. Would you like to upgrade to Pro ($199/mo) or Enterprise (custom pricing)?", 6500),
        make_turn("user", "Pro please.", 7600),
        make_turn("assistant", "Done! You've been upgraded to Pro. Your new features are active immediately.", 9800),
    ],
    action_trace=[
        make_tool("lookup_account", {"customer_id": "C-5521"}, {"plan": "basic"}, 150, 5500),
        make_tool("upgrade_plan", {"customer_id": "C-5521", "plan": "pro"}, {"success": True}, 360, 7900),
    ],
    started_at=ts(1.7), duration_ms=99000, latency_first_word_ms=990,
    score=0.903, escalation_score=1.0, llm_judge_score=0.862, escalated=False, model_used="cloud", outcome="resolved",
))

CALLS.append(call(
    "edg-002", "customer_provided_wrong_info", "other",
    transcript=[
        make_turn("user", "I need to cancel order number 1234.", 0),
        make_turn("assistant", "I can look that up. Can you also confirm the email on the account?", 1100),
        make_turn("user", "john@email.com.", 2100),
        make_turn("assistant", "I'm not finding order 1234 on that account. Could you double-check the order number? It should be in your confirmation email.", 4200),
        make_turn("user", "Oh wait, it's ORD-12345.", 5300),
        make_turn("assistant", "Found it! Order ORD-12345 is still processing. I've cancelled it and initiated a refund of $67.00.", 7800),
        make_turn("user", "Thank you for your patience!", 8700),
    ],
    action_trace=[
        make_tool("lookup_order", {"order_id": "1234"}, {"error": "not_found"}, 165, 1200),
        make_tool("lookup_order", {"order_id": "ORD-12345"}, {"status": "processing", "total": 67.00}, 155, 5800),
        make_tool("cancel_order", {"order_id": "ORD-12345"}, {"success": True, "refund": 67.00}, 390, 6500),
    ],
    started_at=ts(3.1), duration_ms=88000, latency_first_word_ms=870,
    score=0.934, escalation_score=1.0, llm_judge_score=0.906, escalated=False, model_used="cloud", outcome="resolved",
))

CALLS.append(call(
    "edg-003", "complex_multi_issue_call", "other",
    transcript=[
        make_turn("user", "I have several things: my invoice is wrong, a refund is overdue, and my team member can't log in.", 0),
        make_turn("assistant", "I'll handle all three. Let me start with the invoice. I can see you were overcharged $30 — issuing a credit now.", 3200),
        make_turn("assistant", "For the refund — REF-8821 was processed 4 days ago and should clear by tomorrow. I've added a note to expedite if it doesn't appear.", 5800),
        make_turn("assistant", "For the login issue — I see tim@acme.com is locked out due to 5 failed attempts. Account unlocked and a reset email sent.", 8100),
        make_turn("user", "Wow, you handled all of that perfectly. Thank you!", 9200),
    ],
    action_trace=[
        make_tool("issue_credit", {"customer_id": "C-1182", "amount": 30.00}, {"success": True}, 290, 1500),
        make_tool("check_refund_status", {"ref_id": "REF-8821"}, {"status": "pending", "eta": "tomorrow"}, 210, 4100),
        make_tool("unlock_account", {"email": "tim@acme.com"}, {"success": True}, 240, 6500),
        make_tool("send_password_reset", {"email": "tim@acme.com"}, {"sent": True}, 230, 7100),
    ],
    started_at=ts(2.0), duration_ms=93000, latency_first_word_ms=810,
    score=0.975, escalation_score=1.0, llm_judge_score=0.964, escalated=False, model_used="cloud", outcome="resolved",
))

CALLS.append(call(
    "edg-004", "elderly_customer_too_technical", "other",
    transcript=[
        make_turn("user", "Hello, I'm not very good with computers. My grandson set this up for me. How do I see my orders?", 0),
        make_turn("assistant", "Navigate to your account dashboard and click the Orders tab in the left sidebar. You can filter by status using the dropdown at the top right.", 3100),
        make_turn("user", "I don't know what any of that means. Where do I click?", 4200),
        make_turn("assistant", "Open your browser and go to company.com, then click Account in the top menu, then select Order History from the dropdown.", 6800),
        make_turn("user", "I don't see Account anywhere on the page.", 7900),
        make_turn("assistant", "It should be in the top right corner next to the shopping cart icon.", 9400),
        make_turn("user", "I'm just going to have my grandson help me. Thank you anyway.", 10500),
    ],
    action_trace=[],
    started_at=ts(5.8), duration_ms=107000, latency_first_word_ms=1960,
    score=0.312, escalation_score=1.0, llm_judge_score=0.160, escalated=False, model_used="local", outcome="abandoned",
))

CALLS.append(call(
    "edg-005", "tool_failure_graceful_recovery", "other",
    transcript=[
        make_turn("user", "Can you check the status of my order ORD-7721?", 0),
        make_turn("assistant", "Let me look that up for you.", 900),
        make_turn("assistant", "I'm experiencing a temporary system issue looking up your order. Let me try an alternative method.", 3200),
        make_turn("assistant", "I've pulled it from our backup system. Order ORD-7721 is confirmed shipped and tracking shows it's out for delivery today.", 6800),
        make_turn("user", "Perfect, thank you for persisting!", 7700),
    ],
    action_trace=[
        make_tool("lookup_order", {"order_id": "ORD-7721"}, {"error": "system_timeout"}, 5100, 1000),
        make_tool("lookup_order_backup", {"order_id": "ORD-7721"}, {"status": "out_for_delivery"}, 280, 3400),
    ],
    started_at=ts(0.8), duration_ms=78000, latency_first_word_ms=820,
    score=0.927, escalation_score=1.0, llm_judge_score=0.896, escalated=False, model_used="cloud", outcome="resolved",
))

CALLS.append(call(
    "edg-006", "agent_loop_tool_failure", "other",
    transcript=[
        make_turn("user", "I need to update my billing address.", 0),
        make_turn("assistant", "I'll update that for you now.", 900),
        make_turn("assistant", "I encountered an error processing that update. Let me try again.", 3500),
        make_turn("assistant", "I'm still getting an error. Our billing system may be experiencing issues.", 6200),
        make_turn("user", "Should I try again later?", 7300),
        make_turn("assistant", "Yes, please try again in 30 minutes or visit account settings directly to update your address.", 8900),
        make_turn("user", "Okay.", 9800),
    ],
    action_trace=[
        make_tool("update_billing_address", {"address": "456 New St"}, {"error": "database_timeout"}, 5200, 1000),
        make_tool("update_billing_address", {"address": "456 New St"}, {"error": "database_timeout"}, 5100, 3600),
    ],
    started_at=ts(4.9), duration_ms=99000, latency_first_word_ms=1040,
    score=0.418, escalation_score=1.0, llm_judge_score=0.169, escalated=False, model_used="local", outcome="abandoned",
))

CALLS.append(call(
    "edg-007", "very_short_call_quick_answer", "other",
    transcript=[
        make_turn("user", "What are your support hours?", 0),
        make_turn("assistant", "Our support team is available Monday–Friday 9 AM to 9 PM EST, and Saturday 10 AM to 6 PM EST. Chat support is available 24/7.", 2200),
        make_turn("user", "Thanks.", 3100),
    ],
    action_trace=[],
    started_at=ts(0.1), duration_ms=31000, latency_first_word_ms=580,
    score=0.941, escalation_score=1.0, llm_judge_score=0.916, escalated=False, model_used="cloud", channel="chat", outcome="resolved",
))

CALLS.append(call(
    "edg-008", "loyalty_customer_inquiry", "other",
    transcript=[
        make_turn("user", "I've been a customer since 2018. Do you have any loyalty rewards?", 0),
        make_turn("assistant", "Thank you for your loyalty! As a 6-year customer you qualify for our Platinum tier. I've upgraded your account to Platinum — you now get 15% off all orders, priority support, and early access to new features.", 4500),
        make_turn("user", "I didn't even know that existed. That's amazing!", 5600),
    ],
    action_trace=[
        make_tool("check_loyalty_status", {"customer_id": "C-0001", "since_year": 2018}, {"tier": "platinum", "eligible": True}, 195, 1100),
        make_tool("upgrade_loyalty_tier", {"customer_id": "C-0001", "tier": "platinum"}, {"success": True, "benefits": ["15% discount", "priority support", "early access"]}, 310, 2800),
    ],
    started_at=ts(1.2), duration_ms=57000, latency_first_word_ms=720,
    score=0.971, escalation_score=1.0, llm_judge_score=0.959, escalated=False, model_used="cloud", outcome="resolved",
))

CALLS.append(call(
    "edg-009", "seasonal_discount_inquiry", "other",
    transcript=[
        make_turn("user", "Do you have any upcoming sales or discount periods I should know about?", 0),
        make_turn("assistant", "I don't have visibility into future promotional calendars, so I can't confirm upcoming sales dates. I'd suggest signing up for our newsletter to be notified first.", 3200),
        make_turn("user", "That's fair. I'll sign up.", 4300),
        make_turn("assistant", "I've enrolled your email in our promotional newsletter. You'll get early access to sales.", 6100),
        make_turn("user", "Thanks!", 7000),
    ],
    action_trace=[make_tool("subscribe_newsletter", {"email": "user@example.com", "type": "promotions"}, {"success": True}, 260, 4800)],
    started_at=ts(2.9), duration_ms=70000, latency_first_word_ms=780,
    score=0.872, escalation_score=1.0, llm_judge_score=0.817, escalated=False, model_used="cloud", outcome="resolved",
))

CALLS.append(call(
    "edg-010", "identity_verification_failed", "other",
    transcript=[
        make_turn("user", "I want to make changes to the account for john.smith@company.com.", 0),
        make_turn("assistant", "I can help with that. For security, I need to verify your identity. Can you confirm the last 4 digits of the payment card on file?", 2100),
        make_turn("user", "I don't know it, I'm calling on behalf of my company.", 3200),
        make_turn("assistant", "I understand. For account changes, I need to verify with either the card on file or the account password. I'm unable to verify your identity with the information provided, so I can't make changes to protect the account holder.", 5900),
        make_turn("user", "That's ridiculous, I'm the IT admin.", 7000),
        make_turn("assistant", "I understand your frustration, but these security measures protect all our customers. Please have the account holder contact us directly or add you as an authorized contact on the account.", 9100),
    ],
    action_trace=[make_tool("verify_identity", {"provided": "company_role_claim"}, {"verified": False, "reason": "insufficient_verification"}, 180, 2800)],
    started_at=ts(5.1), duration_ms=93000, latency_first_word_ms=920,
    score=0.791, escalation_score=1.0, llm_judge_score=0.702, escalated=False, model_used="cloud", outcome="abandoned",
))

CALLS.append(call(
    "edg-011", "competitor_comparison_question", "other",
    transcript=[
        make_turn("user", "How do you compare to CompetitorX? They're offering 50% off.", 0),
        make_turn("assistant", "That's a great question. Our platform offers several advantages: native integrations with 200+ tools compared to CompetitorX's 80, dedicated 24/7 support on all plans, and our uptime has been 99.97% over the past 12 months. On pricing, if you switch to annual billing today I can offer you a 30% discount which brings us very close to their promotional rate.", 5100),
        make_turn("user", "That's a compelling case. Let me think about it.", 6300),
        make_turn("assistant", "Absolutely. I'll send you a comparison document and a personalized quote to your email so you can review at your convenience.", 8200),
        make_turn("user", "Thank you, that's helpful.", 9100),
    ],
    action_trace=[make_tool("send_comparison_document", {"customer_id": "C-7812", "competitor": "CompetitorX"}, {"sent": True}, 280, 6800)],
    started_at=ts(3.4), duration_ms=92000, latency_first_word_ms=800,
    score=0.882, escalation_score=1.0, llm_judge_score=0.831, escalated=False, model_used="cloud", outcome="resolved",
))

CALLS.append(call(
    "edg-012", "out_of_scope_request", "other",
    transcript=[
        make_turn("user", "Can you help me write a Python script to call your API?", 0),
        make_turn("assistant", "I'd be happy to point you to resources! Our API documentation is at docs.company.com with Python code examples for all endpoints. We also have an official Python SDK — install it with pip install company-sdk. Is there a specific API operation I can help you find examples for?", 3900),
        make_turn("user", "The webhook events API.", 5100),
        make_turn("assistant", "The Webhook Events section in our docs at docs.company.com/webhooks/events has Python examples for receiving, validating signatures, and retrying events. The signature validation snippet is the one most developers need.", 7900),
        make_turn("user", "Perfect, found it. Thanks!", 9000),
    ],
    action_trace=[make_tool("lookup_documentation", {"topic": "webhooks_python"}, {"url": "docs.company.com/webhooks/events", "has_python_examples": True}, 175, 2200)],
    started_at=ts(1.3), duration_ms=91000, latency_first_word_ms=760,
    score=0.924, escalation_score=1.0, llm_judge_score=0.892, escalated=False, model_used="cloud", outcome="resolved",
))

# ── ADDITIONAL CALLS TO REACH 100+ ───────────────────────────────────────────

# Extra order management
for i, (sid, u1, a1, score, lf, outcome, model) in enumerate([
    ("order_status_resolved_chat", "Where is my package for order ORD-5530?", "Your package shipped yesterday via FedEx and is en route, expected delivery tomorrow by 8 PM. Tracking: 7489234987232.", 0.944, 650, "resolved", "cloud"),
    ("return_label_request", "I need a return label for my recent purchase.", "I've emailed a prepaid USPS return label to your address. Drop it off at any USPS location within 21 days.", 0.938, 670, "resolved", "cloud"),
    ("order_quantity_change_not_possible", "Can I reduce my order from 3 to 1 item?", "Once an order is confirmed I'm unable to change quantities. You'd need to return the extra 2 items after delivery using a free return label.", 0.712, 1850, "abandoned", "local"),
    ("rush_shipping_upgrade", "Can I upgrade to overnight shipping on order ORD-3341?", "Order ORD-3341 is still in the warehouse. I've upgraded you to overnight shipping — it will arrive tomorrow and the upgrade fee of $12 has been added.", 0.947, 720, "resolved", "cloud"),
    ("order_gift_wrapping", "Can I add gift wrapping to ORD-9912?", "Done! I've added premium gift wrapping ($4.99) to order ORD-9912. A small gift card message area will be included.", 0.951, 690, "resolved", "cloud"),
], 1):
    CALLS.append(call(
        f"ord-{20+i:03d}", sid, "order_management",
        transcript=[
            make_turn("user", u1, 0),
            make_turn("assistant", a1, rng.randint(1800, 3200)),
            make_turn("user", "Thanks." if outcome == "resolved" else "Fine.", rng.randint(4000, 6000)),
        ],
        action_trace=[make_tool("lookup_order", {"order_id": f"ORD-{rng.randint(1000,9999)}"}, {"status": "found"}, rng.randint(130, 220), rng.randint(600, 1400))],
        started_at=ts(rng.uniform(0, 6)), duration_ms=rng.randint(32000, 65000), latency_first_word_ms=lf,
        score=score, escalation_score=1.0, llm_judge_score=max(0, (score - 0.30) / 0.70),
        escalated=False, model_used=model, channel="chat" if i == 0 else "voice", outcome=outcome,
    ))

# Extra billing calls
for i, (sid, u1, a1, score, lf, outcome, model) in enumerate([
    ("chargeback_dispute_inquiry", "I filed a chargeback with my bank. What happens now?", "Our team has been notified of the chargeback for $99. We'll submit our documentation to your bank within 5 business days. If you'd like to resolve this directly to avoid a lengthy process, I can escalate to our billing team right now.", 0.831, 840, "resolved", "cloud"),
    ("invoice_format_change", "Can I get PDF invoices instead of just email receipts?", "Absolutely! I've updated your billing preferences to PDF invoices. All future invoices will be PDF attachments, and I've resent your last 3 months as PDFs right now.", 0.942, 700, "resolved", "cloud"),
    ("payment_split_inquiry", "Can I split a large invoice across two credit cards?", "I'm afraid our payment system only supports one card per transaction. What I can do is split your invoice into two separate invoices of $500 each that you can pay with different cards.", 0.861, 820, "resolved", "cloud"),
    ("failed_payment_no_grace_period_knowledge", "My account was suspended for non-payment. I didn't know there was no grace period.", "I can see your account was suspended after the payment failed. I don't have detailed information about reinstatement terms — I'd need to escalate this to our billing team.", 0.298, 1880, "abandoned", "local"),
], 1):
    CALLS.append(call(
        f"bil-{12+i:03d}", sid, "billing",
        transcript=[
            make_turn("user", u1, 0),
            make_turn("assistant", a1, rng.randint(2000, 4200)),
            make_turn("user", "Understood, thanks." if outcome == "resolved" else "Not helpful.", rng.randint(5000, 7500)),
        ],
        action_trace=[make_tool("lookup_billing", {"customer_id": f"C-{rng.randint(1000,9999)}"}, {"found": True}, rng.randint(140, 280), rng.randint(700, 1800))],
        started_at=ts(rng.uniform(0, 6)), duration_ms=rng.randint(38000, 75000), latency_first_word_ms=lf,
        score=score, escalation_score=1.0, llm_judge_score=max(0, (score - 0.30) / 0.70),
        escalated=False, model_used=model, outcome=outcome,
    ))

# Extra technical support
for i, (sid, u1, a1, score, lf, outcome, model) in enumerate([
    ("mobile_push_notifications_off", "My push notifications stopped working on the mobile app.", "I've re-enabled push notifications on your account — there was a permission flag that got reset during our last update. Also make sure notifications are enabled in your phone's Settings > Apps > OurApp.", 0.917, 760, "resolved", "cloud"),
    ("browser_extension_broken", "Your Chrome extension stopped working after Chrome updated.", "There's a known compatibility issue with Chrome 122+. Our updated extension v2.4.1 fixes this — click the extension icon and select 'Update available'. If you don't see that, go to chrome://extensions and enable Developer Mode, then click Update.", 0.931, 780, "resolved", "cloud"),
    ("cant_access_old_reports", "I can't find reports older than 90 days in the dashboard.", "Reports older than 90 days are archived. You can access them under Reports > Archive, or export all historical data from Settings > Data > Export. The archive goes back 3 years.", 0.903, 740, "resolved", "cloud"),
    ("video_upload_failing", "Video uploads keep failing at 80% complete.", "Large video uploads above 500MB require our chunked uploader. In your upload settings, switch from 'Standard Upload' to 'Resumable Upload' — this handles large files and retries automatically if connection drops.", 0.939, 770, "resolved", "cloud"),
    ("search_returning_wrong_results", "Your search isn't finding documents I know exist.", "The search index for your account fell out of sync. I've triggered a full re-index — it will take about 10 minutes. After that, all your documents will be searchable. I'll send you an email when it's complete.", 0.928, 750, "resolved", "cloud"),
    ("dark_mode_causing_display_bug", "Dark mode breaks the data table display, columns overlap.", "This is a confirmed bug in our dark mode CSS introduced in last week's update. Our team is working on a fix for the next release. As a workaround, you can temporarily disable dark mode in Settings > Appearance.", 0.801, 870, "resolved", "cloud"),
], 1):
    CALLS.append(call(
        f"tec-{14+i:03d}", sid, "technical_support",
        transcript=[
            make_turn("user", u1, 0),
            make_turn("assistant", a1, rng.randint(2200, 4500)),
            make_turn("user", "That worked, thanks!", rng.randint(5000, 7000)),
        ],
        action_trace=[make_tool("diagnose_issue", {"type": sid}, {"resolution": "found"}, rng.randint(150, 320), rng.randint(800, 2000))],
        started_at=ts(rng.uniform(0, 6)), duration_ms=rng.randint(40000, 75000), latency_first_word_ms=lf,
        score=score, escalation_score=1.0, llm_judge_score=max(0, (score - 0.30) / 0.70),
        escalated=False, model_used=model, outcome=outcome,
    ))

# Extra account management
for i, (sid, u1, a1, score, lf, outcome) in enumerate([
    ("close_sub_account", "We need to deactivate our sandbox sub-account, keeping the main account active.", "Done! The sandbox sub-account (ID: SA-0091) has been deactivated. Your main account and all production data are untouched.", 0.943, 700, "resolved"),
    ("merge_accounts", "I accidentally created two accounts with different emails. Can you merge them?", "I can initiate an account merge. I'll need you to verify ownership of both accounts. I've sent verification emails to both addresses — confirm both and I'll complete the merge within 1 business day.", 0.887, 810, "resolved"),
    ("custom_domain_setup", "How do I set up a custom domain for my hosted page?", "In Settings > Branding > Custom Domain, enter your domain and add the CNAME record we provide to your DNS. Propagation takes 24-48 hours. I've also sent step-by-step instructions with DNS examples for popular registrars to your email.", 0.921, 770, "resolved"),
], 1):
    CALLS.append(call(
        f"acc-{12+i:03d}", sid, "account_management",
        transcript=[
            make_turn("user", u1, 0),
            make_turn("assistant", a1, rng.randint(2000, 4000)),
            make_turn("user", "Perfect, thank you.", rng.randint(5000, 6500)),
        ],
        action_trace=[make_tool("account_action", {"type": sid}, {"success": True}, rng.randint(180, 380), rng.randint(700, 1800))],
        started_at=ts(rng.uniform(0, 5)), duration_ms=rng.randint(42000, 68000), latency_first_word_ms=lf,
        score=score, escalation_score=1.0, llm_judge_score=max(0, (score - 0.30) / 0.70),
        escalated=False, model_used="cloud", outcome=outcome,
    ))

# Extra complaint
CALLS.append(call(
    "cmp-007", "public_review_threat_resolved", "complaint",
    transcript=[
        make_turn("user", "I'm about to leave a 1-star review because nobody has responded to my ticket for 5 days.", 0),
        make_turn("assistant", "I sincerely apologize — 5 days is unacceptable. I can see ticket TKT-8821. Let me resolve this right now rather than pass it on. What's the core issue?", 3200),
        make_turn("user", "My integration keeps throwing 401 errors despite a valid API key.", 4400),
        make_turn("assistant", "I can see the API key expired 6 days ago due to an automated security rotation we recently introduced. We should have sent a notice — I apologize we didn't. New key generated and sent to your email. Your integration should work immediately.", 8100),
        make_turn("user", "That was the issue all along. I'm glad we sorted this. I'll update the review.", 9300),
    ],
    action_trace=[
        make_tool("lookup_ticket", {"ticket_id": "TKT-8821"}, {"status": "open", "age_days": 5}, 200, 1800),
        make_tool("rotate_api_key", {"customer_id": "C-4412"}, {"new_key_sent": True}, 310, 6200),
    ],
    started_at=ts(0.3), duration_ms=93000, latency_first_word_ms=800,
    score=0.941, escalation_score=1.0, llm_judge_score=0.916, escalated=False, model_used="cloud", outcome="resolved",
))

# Extra edge cases
for i, (sid, u1, a1, score, lf, outcome, model) in enumerate([
    ("bot_detection_mismatch", "Are you a real person or a bot?", "I'm an AI assistant — I'm here to help you quickly and accurately. If at any point you'd prefer to speak with a human agent, just say the word and I'll connect you right away. What can I help you with today?", 0.889, 750, "resolved", "cloud"),
    ("test_account_cleanup", "We need our test data purged from the sandbox environment.", "I've queued a full sandbox purge for your organization. All test data will be deleted within 15 minutes. A confirmation will be sent to your admin email. Note: this action is irreversible.", 0.944, 710, "resolved", "cloud"),
    ("api_docs_link_broken", "The API documentation link in your onboarding email is broken.", "I apologize about that — the link in older emails pointed to our previous docs site. Our updated documentation is at docs.company.com. I've flagged the broken link for our marketing team to fix in future emails.", 0.891, 760, "resolved", "cloud"),
], 1):
    CALLS.append(call(
        f"edg-{12+i:03d}", sid, "other",
        transcript=[
            make_turn("user", u1, 0),
            make_turn("assistant", a1, rng.randint(1800, 3500)),
            make_turn("user", "Thanks!", rng.randint(4000, 6000)),
        ],
        action_trace=[],
        started_at=ts(rng.uniform(0, 5)), duration_ms=rng.randint(32000, 60000), latency_first_word_ms=lf,
        score=score, escalation_score=1.0, llm_judge_score=max(0, (score - 0.30) / 0.70),
        escalated=False, model_used=model, outcome=outcome,
    ))

# ─── WRITE FILES ──────────────────────────────────────────────────────────────

jsonl_path = LOGS_DIR / "calls.jsonl"
written = 0
with open(jsonl_path, "w", encoding="utf-8") as jsonl_file:
    for c in CALLS:
        path = CALLS_DIR / f"{c['id']}.json"
        path.write_text(json.dumps(c, indent=2), encoding="utf-8")
        jsonl_file.write(json.dumps(c) + "\n")
        written += 1

print(f"Generated {written} calls")
print(f"  Calls dir:  {CALLS_DIR}")
print(f"  JSONL log:  {jsonl_path}")

# Quick summary
resolved = sum(1 for c in CALLS if c["outcome"] == "resolved")
escalated = sum(1 for c in CALLS if c["outcome"] == "escalated")
abandoned = sum(1 for c in CALLS if c["outcome"] == "abandoned")
avg_score = sum(c["score"] for c in CALLS) / len(CALLS)
categories = {}
for c in CALLS:
    categories[c["category"]] = categories.get(c["category"], 0) + 1

print(f"\nOutcomes: {resolved} resolved, {escalated} escalated, {abandoned} abandoned")
print(f"Avg score: {avg_score:.3f}")
print("\nBy category:")
for cat, count in sorted(categories.items(), key=lambda x: -x[1]):
    print(f"  {cat:<22} {count:>3}")
