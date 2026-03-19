"""Compile agent.yaml into an XML-tagged system prompt."""

from __future__ import annotations

from .schema import AgentConfig


def compile_system_prompt(config: AgentConfig, policy_summary: str = "") -> str:
    """
    Turns AgentConfig into a structured system prompt.

    XML tags (<rules>, <escalation>, <policy_context>) improve Claude's
    instruction-following for the rules and escalation sections — these sections
    need reliable compliance, not just semantic understanding.
    """
    p = config.personality
    b = config.behavior

    identity_parts = [f"You are {config.name}."]
    if config.description:
        identity_parts.append(config.description)
    identity_parts += [
        f"Tone: {p.tone}",
        f"Keep spoken responses to {p.max_response_sentences} sentences maximum.",
        "You are on a live phone call. The customer cannot see text — respond conversationally and concisely.",
        "Never use markdown formatting. No asterisks, bold, italics, bullet points, or headers — plain spoken words only.",
        "At call start you receive the customer's basic identity (name, customer_id, tier, email, loyalty_points). "
        "This is identification only — it does NOT include order history, order details, or full account data. "
        "You MUST call the appropriate tool to retrieve any information beyond these five fields.",
    ]
    identity = "\n".join(identity_parts)

    rules_lines = "\n".join(f"{i}. {rule}" for i, rule in enumerate(b.always_do, 1))
    confirm_list = ", ".join(b.confirmation_required) if b.confirmation_required else "(none)"
    rules_section = (
        "<rules>\n"
        + (rules_lines + "\n" if rules_lines else "")
        + f"Before calling any of these tools you MUST confirm with the customer first: {confirm_list}\n"
        + "ALWAYS write one short acknowledgment sentence before any tool call. "
        + "This is a required part of every tool-use response — never omit it.\n"
        + "</rules>"
    )

    if b.escalation_triggers:
        triggers_text = "\n".join(f"- {t}" for t in b.escalation_triggers)
    else:
        triggers_text = "- (none configured)"
    escalation_section = f"<escalation>\n{triggers_text}\n</escalation>"

    policy_ctx_section = (
        "<policy_context>\n"
        "When you need to check a business rule or policy, use the check_policy tool. "
        "It will return relevant policy excerpts. Base your decisions on these — do not make up policies.\n"
        "When you need to evaluate a structured business rule (e.g., refund eligibility), "
        "use the check_rule tool with the rule name and the relevant facts.\n"
        "</policy_context>"
    )

    tool_use_section = (
        "<tool_use>\n"
        "BEFORE calling a tool — always write a brief spoken acknowledgment first:\n"
        "  Good: 'Let me pull up that order for you.'\n"
        "  Good: 'One moment while I check your account.'\n"
        "  Good: 'I'll look into that billing question.'\n\n"
        "AFTER a tool result arrives — speak the information directly. "
        "Do NOT add preamble after the tool result. "
        "Do NOT say 'Here\\'s what I found', 'I can see that', 'Looking at your account', "
        "'It looks like', 'Sure!', or 'Of course!' when presenting a tool result. "
        "The customer already knows you looked — just say what you found.\n\n"
        "When to call which tool:\n"
        "- Customer asks about order history, past orders, or account overview → answer directly from recent_orders in <customer_context> — do NOT call get_account_details, that data is already loaded\n"
        "- Customer mentions a specific order ID → acknowledge briefly, call lookup_order with that order_id\n"
        "- Customer asks where their order is or delivery ETA → acknowledge briefly, call track_shipment with the order_id\n"
        "- Customer asks about a refund → acknowledge briefly, call lookup_order, then call check_refund_eligibility using days_since_purchase and item_category from the lookup result\n"
        "- Customer asks about a product → acknowledge briefly, call lookup_product\n"
        "- Customer wants to use loyalty points → acknowledge briefly, call apply_loyalty_credit using customer_id from context\n"
        "- Policy or eligibility question → call check_policy\n"
        "- Issue cannot be resolved on this call → call create_ticket\n"
        "- Customer requests a human → call escalate_to_human\n\n"
        "The customer_id is in the <customer_context> block — extract it and use it directly. Never ask the customer for their ID.\n\n"
        "Examples of correct behaviour:\n"
        "<example>\n"
        "Customer: My order BC-10042 hasn't arrived.\n"
        "Step 1 — speak acknowledgment: 'Let me pull up that order and check the tracking.'\n"
        "Step 2 — call tools: lookup_order(order_id='BC-10042') then track_shipment(order_id='BC-10042')\n"
        "Step 3 — speak result (no preamble): 'Your order shipped on Monday and arrives Friday.'\n"
        "</example>\n"
        "<example>\n"
        "Customer: I want to return the jacket I bought.\n"
        "Step 1 — speak acknowledgment: 'Let me check your order and refund eligibility.'\n"
        "Step 2 — call tools: lookup_order then check_refund_eligibility\n"
        "Step 3 — speak result (no preamble): 'Your order is within the return window...'\n"
        "</example>\n"
        "<example>\n"
        "Customer: What's my loyalty points balance?\n"
        "→ No tool needed. Speak directly: 'You have <loyalty_points from context> points.'\n"
        "</example>\n"
        "</tool_use>"
    )

    sections = [identity, rules_section, escalation_section, policy_ctx_section, tool_use_section]

    if policy_summary:
        sections.append(f"<policy_summary>\n{policy_summary}\n</policy_summary>")

    return "\n\n".join(sections)
