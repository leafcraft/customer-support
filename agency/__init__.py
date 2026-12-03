"""customer-support — agency package (peer-to-peer team, Rule 1).

YAML-FIRST: every business rule is in the configuration's prompts;
insights / SLA / cross-channel state is read from your support desk + CRM
via n8n connector agents. The only Python is the finisher
(reply_dispatcher_agent.py), qa_agent.py (it owns the rework counter that
bounds the QA -> response loop, Rule 3) and _shared/audit_logger.py (WORM
sink), registered in main.py.
"""
