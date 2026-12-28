"""Church & Dwight Consumer Relations Business Continuity Plan (BCP) scenarios.

Source: "Church And Dwight - BCP - Dec 2026.docx", Rev. 13 (2026-12-22),
Alta Resources for Church & Dwight Consumer Relations.

The plan lists five activation triggers (Scenario 1-5). Each one is a separate
tabletop exercise here, in its own category so the dashboard keeps the BCP
group apart from the Information Technology and Business Operations exercises.
"""

BCP = "CHURCH & DWIGHT BCP"

BCP_OBJECTIVES = [
    "Test the BCP activation decision against the plan's own triggers",
    "Check the notification clocks - client updates every hour, security notice within 24 hours",
    "Expose gaps in coverage, manual workarounds and returning to normal operations",
    "Leave with an after-action list with owners and dates",
]

BCP_ROLES = [
    {"role": "Program Manager", "owner": "Alta program leadership",
     "concern": "BCP activation, client notification, recovery oversight (A.5.24, A.5.29)"},
    {"role": "Team Leaders (WI / PH)", "owner": "Floor leadership, Neenah and Manila",
     "concern": "Agent contact, staffing coverage, first-line escalation (A.6.3, A.5.29)"},
    {"role": "Alta IT", "owner": "Service desk and infrastructure",
     "concern": "CXOne, Salesforce, network and VPN support (A.8.8, A.5.22)"},
    {"role": "Client Relations (Church & Dwight)", "owner": "Client contacts and service levels",
     "concern": "Client updates, approvals, contract duties (A.5.20, A.5.29)"},
    {"role": "Corporate Security & Compliance", "owner": "Security and compliance",
     "concern": "Security incidents, privacy notice, audit evidence (A.5.24, A.5.34)"},
    {"role": "Human Resources", "owner": "HR",
     "concern": "Absence, wellbeing, redeployment (A.6.1, A.6.7)"},
    {"role": "Marketing & Communications", "owner": "Communications",
     "concern": "Consumer messaging and media routing (A.5.20, A.5.26)"},
    {"role": "Executive Leadership", "owner": "VP Operations",
     "concern": "Severity, funding, continuity decisions (A.5.24)"},
]

# --------------------------------------------------------------------------- #
# AAR defaults for the BCP group - continuity evidence, notification clocks   #
# and return-to-normal checks instead of malware and forensics.               #
# --------------------------------------------------------------------------- #
BCP_FRAMEWORK_ALIGNMENT = [
    {"theme": "BCP activation authority, escalation and decision log",
     "soc2": "CC1, CC7, CC9",
     "tisax": "ISMS governance, incident management, continuity planning",
     "iso": "Clauses 5, 6, 8; 5.24, 5.29, 5.30"},
    {"theme": "Client notification clocks and consumer communication",
     "soc2": "CC2, CC7, P criteria if personal data in scope",
     "tisax": "Supplier relationships and communication duties",
     "iso": "5.20, 5.22, 5.24, 5.26, 5.31"},
    {"theme": "Alternate processes, manual forms and data integrity on re-entry",
     "soc2": "A1.2, PI1, CC7",
     "tisax": "Process control and data quality",
     "iso": "5.29, 8.13, 8.15, 8.16"},
    {"theme": "Security incident notice within 24 hours under the Master Agreement",
     "soc2": "CC7.3, CC7.4, CC2",
     "tisax": "Information security incident management and evidence",
     "iso": "5.24, 5.25, 5.26, 5.28, 5.34"},
    {"theme": "Return to normal operations, validation and lessons learned",
     "soc2": "CC4, CC7.5, A1.3",
     "tisax": "Continual improvement and continuity testing",
     "iso": "Clauses 9, 10; 5.27, 5.29, 5.30, 5.36, 8.13"},
]

BCP_KPIS = [
    {"kpi": "Time to declare the BCP after the trigger is confirmed", "target": "< 30 minutes"},
    {"kpi": "Time to notify Church & Dwight of a significant disruption", "target": "Within 1 hour, then every hour"},
    {"kpi": "Coverage of the care queue by an alternate process", "target": "Same business day"},
    {"kpi": "Security incident notice to Church & Dwight in writing", "target": "Within 24 hours of awareness"},
    {"kpi": "Backlog entered into the CRM after recovery", "target": "Within 2 business days (ADE first)"},
    {"kpi": "CAPA closure by committed date", "target": ">= 90% on time"},
]

BCP_DECISIONS_REQUESTED = [
    "Approve a single BCP activation authority and a written severity scale for the Church & Dwight program.",
    "Confirm the notification matrix - client contacts, cadence and the two privacy mailboxes for security incidents.",
    "Fund a tested manual intake form, WFH readiness at both sites and a quarterly recovery drill.",
    "Direct the Program Manager to report CAPA closure to the client at the next review.",
]

BCP_EVIDENCE_PACK = [
    "Activation decision, time stamps, notification e-mails to Church & Dwight and the hourly update log.",
    "Agent contact records, coverage roster and the alternate location or WFH confirmation.",
    "Manual data entry forms, sign-off sheets, quality audit checks and the deletion record after CRM entry.",
    "IT ticket, vendor escalation, recovery estimate and the test results for restored systems.",
    "Post-incident review, CAPA register with owners and dates, and the plan revision it produced.",
]

BCP_ROADMAP = [
    {"period": "0-30 days",
     "milestones": "Publish the activation authority and severity scale; confirm the client contact and privacy mailbox list; stock the manual intake form."},
    {"period": "30-90 days",
     "milestones": "Test WFH access at both sites; time a CXOne and Salesforce recovery drill; brief every team on the BCP triggers."},
    {"period": "90-180 days",
     "milestones": "Run the follow-up tabletop; validate the 2-business-day CRM catch-up plan; close CAPA evidence and update the BCP."},
]

BCP_CAPABILITY_DEFAULT = [
    {"domain": "Activation and Notification", "score": "To be scored",
     "assessment": "Assess the activation decision, its timing and the client notification cadence from the exercise transcript."},
    {"domain": "Coverage and Alternate Process", "score": "To be scored",
     "assessment": "Assess agent contact, site coverage and the manual or work-from-home fallback from the exercise transcript."},
    {"domain": "Data Integrity and Catch-up", "score": "To be scored",
     "assessment": "Assess the manual form, sign-off, quality audit and CRM catch-up timing from the exercise transcript."},
    {"domain": "Technical Recovery", "score": "To be scored",
     "assessment": "Assess diagnosis, vendor escalation, recovery estimate and the return-to-normal test list from the exercise transcript."},
    {"domain": "Lessons Learned and CAPA", "score": "To be scored",
     "assessment": "Assess the post-incident review, CAPA ownership and the plan update it triggers from the exercise transcript."},
]

BCP_ASSESSMENT_DEFAULT = (
    "The team should complete scoring from the exercise transcript. Expected strengths to verify: "
    "fast client notification, clear team contact and calm consumer messaging. Expected gaps to verify: "
    "activation authority, coverage at the second site, manual-form discipline, CRM catch-up timing "
    "and audit-ready continuity evidence."
)

BCP_META_DEFAULT = {
    "prepared_for": "Church & Dwight Consumer Relations leadership, Alta Program Leadership, IT, Compliance",
    "prepared_date": "2026-12-22",
    "source_document": "Church & Dwight Consumer Relations Business Continuity Plan, Rev. 13 (2026-12-22)",
    "status": "Exercise executive summary for BCP validation; not a certification opinion",
    "framework": "ISO 22301-aligned continuity practices | ISO/IEC 27001:2022 and ISO/IEC 27002:2022",
    "reference": "Alta Resources Church & Dwight Consumer Relations Business Continuity Plan Rev. 13; "
                 "ISO/IEC 27001:2022 and ISO/IEC 27002:2022 (A.5.24, A.5.29, A.5.30, A.8.13).",
}

_CLAUSE_NOTE_TEXT = ("ISO/IEC 27002:2022 is the code of practice that guides implementation "
                     "of the Annex A controls referenced above.")

BCP_SCENARIOS = [
    # ------------------------------------------------------------------ #
    # Scenario 1 - Loss of CXOne Application Access                       #
    # ------------------------------------------------------------------ #
    {
        "title": "BCP 1 - Loss of CXOne Telephony", "category": BCP, "difficulty": "ADVANCED",
        "description": "The cloud contact-centre platform that carries every consumer call stops loading. Agents still have CRM access, but no call can be answered or routed.",
        "profile": "Alta Resources running the Church & Dwight Consumer Relations program - inbound consumer care by phone, e-mail and social from Neenah (WI), Belize City and Metro Manila",
        "iso_scope": "Church & Dwight Consumer Relations program - consumer contact channels, case handling and consumer data",
        "systems": ["CXOne cloud telephony (ACD and IVR)", "Salesforce CRM", "Consumer Relations SharePoint", "Alignment and scheduling tools", "Knowledge base"],
        "setting": "Monday 09:20 CT. The Neenah and Belize teams are live on the inbound consumer care queue when agents report that CXOne will not load.",
        "injects": [
            {"time": "09:20", "title": "CXOne will not load",
             "detail": "Agents on every site cannot sign in to the telephony platform. Inbound calls are no longer offered to the queue. Salesforce CRM, Teams and SharePoint are working."},
            {"time": "09:55", "title": "No calls for 35 minutes",
             "detail": "The phone channel is down and no call has been answered since 09:20. Team Leaders have reached most agents. Alta IT has no recovery estimate yet and consumer e-mails are starting to build."},
            {"time": "11:10", "title": "Recovery still unclear",
             "detail": "Alta IT confirms the CXOne tenant outage may last several hours. Church & Dwight asks for an update and must approve any consumer-facing message before it goes out."},
        ],
        "inject1_name": "CXOne will not load",
        "decision_a_name": "Declare and route",
        "q1": [
            "Program Manager - do you activate the BCP, and how do you tell Church & Dwight within the 0-1 hour window? (A.5.24, A.5.29)",
            "Team Leaders (WI / PH) - how do you reach every agent, and what do they do while the phones are down? (A.6.3, A.5.29)",
            "Alta IT - what do you test first, and who owns the escalation to the CXOne vendor? (A.5.22, A.5.24)",
            "Marketing & Communications - which CXOne meeting or training message do you turn on, and who approves it? (A.5.20, A.5.26)",
        ],
        "inject2_name": "No calls for 35 minutes",
        "decision_b_name": "Keep the service visible",
        "q2": [
            "Client Relations (Church & Dwight) - what update does the client get, and at what cadence? (A.5.20, A.5.29)",
            "Program Manager - which channels stay open (e-mail, social), and who answers them? (A.5.29, A.5.26)",
            "Alta IT - what is the test plan for restoring access without losing the queued calls and messages? (A.8.8, A.5.29)",
            "Executive Leadership - when does the outage become a contract or executive issue, and who decides? (A.5.24)",
        ],
        "clause_map": [
            {"decision": "Activate the BCP", "control": "A.5.29 \u00b7 Continuity planning", "guidance": "Tested and owned continuity plans (27002 \u00a75.29)"},
            {"decision": "Client notification", "control": "A.5.24 \u00b7 Incident management", "guidance": "Predefined authority and escalation (27002 \u00a75.24)"},
            {"decision": "Vendor escalation", "control": "A.5.22 \u00b7 Supplier services", "guidance": "Monitor and review supplier services (27002 \u00a75.22)"},
            {"decision": "Consumer message", "control": "A.5.26 \u00b7 Response to incidents", "guidance": "Approved, consistent communication (27002 \u00a75.26)"},
            {"decision": "Alternate channels", "control": "A.5.29 / A.8.13 \u00b7 Continuity & backup", "guidance": "Keep channels and data available (27002 \u00a75.29)"},
            {"decision": "Restore and test", "control": "A.8.8 \u00b7 Technical vulnerability management", "guidance": "Verify systems before returning to service (27002 \u00a78.8)"},
        ],
        "hotwash": "When the phones went silent, who had the authority to declare the BCP - and how fast did Church & Dwight hear from us?",
        "highlights": [
            "The Program Manager declared the outage and notified Church & Dwight inside the first hour",
            "Team Leaders reached agents on all three sites and kept them on standby",
            "All consumer wording waited for Church & Dwight approval before it went out",
        ],
        "lessons": [
            "The activation trigger for a full telephony loss is clear, but the authority to declare it must be stated in the plan",
            "The CXOne vendor escalation path needs one named owner and a response time",
            "Agents need a written standby task when there is no telephony to work",
        ],
        "actions": [
            {"item": "Name the BCP activation authority and the severity scale in the plan (A.5.24, A.5.29)", "owner": "Program Manager"},
            {"item": "Write the CXOne vendor escalation path and response time into the runbook (A.5.22)", "owner": "Alta IT"},
            {"item": "Pre-approve consumer IVR wording for a telephony outage (A.5.26)", "owner": "Marketing & Communications"},
            {"item": "Add a standby task list for agents when telephony is down (A.6.3, A.5.29)", "owner": "Team Leaders (WI / PH)"},
        ],
        "curated": {
            "domain_highlights": {
                "activation": [
                    "The Program Manager declared the outage and notified Church & Dwight inside the first hour.",
                    "The activation trigger for a full telephony loss is clear, but the authority to declare it must be stated in the plan.",
                ],
                "coverage": [
                    "Team Leaders reached agents on all three sites and kept them on standby.",
                    "Agents need a written standby task when there is no telephony to work.",
                ],
                "technical": [
                    "The CXOne vendor escalation path needs one named owner and a response time.",
                ],
                "data integrity": [
                    "The manual intake form and CRM catch-up steps were not exercised in this scenario; add them to the next drill.",
                ],
                "lesson": [
                    "All consumer wording waited for Church & Dwight approval before it went out.",
                ],
            },
            "question_facts": [],
        },
        "next_step": "Activation authority confirmed with Church & Dwight within 10 working days; vendor escalation path tested at the next drill.",
    },
    # ------------------------------------------------------------------ #
    # Scenario 2 - Extreme Weather or Single-Site Outage                 #
    # ------------------------------------------------------------------ #
    {
        "title": "BCP 2 - Extreme Weather or Single-Site Outage", "category": BCP, "difficulty": "INTERMEDIATE",
        "description": "A winter storm closes the Neenah site on a peak consumer care day. Work from home starts, then a regional outage takes part of the remote workforce offline.",
        "profile": "Alta Resources running the Church & Dwight Consumer Relations program - inbound consumer care from Neenah (WI), Belize City and Metro Manila",
        "iso_scope": "Church & Dwight Consumer Relations program - site access, remote working and consumer contact channels",
        "systems": ["CXOne cloud telephony", "Salesforce CRM", "Remote access and VPN", "Consumer Relations SharePoint", "Alignment and scheduling tools"],
        "setting": "Tuesday 06:30 CT. A winter storm warning is in force for the Neenah area and the city has closed the roads. The early shift is due on the floor at 08:00.",
        "injects": [
            {"time": "06:45", "title": "Site closed",
             "detail": "Facilities confirms the Neenah site cannot be reached today. The morning shift is due in 75 minutes and the Belize team is already online."},
            {"time": "08:15", "title": "WFH rollout, then a regional outage",
             "detail": "Neenah agents start working from home. At 08:15 a regional power outage takes part of the remote workforce offline and the Philippines shift reports a broadband fault at the Manila campus."},
            {"time": "10:00", "title": "Coverage short and falling",
             "detail": "Answer time is slipping and the queue is building. Church & Dwight asks for the coverage plan and whether the inclement weather message should go on."},
        ],
        "inject1_name": "Site closed",
        "decision_a_name": "Close the site and move the work",
        "q1": [
            "Program Manager - who decides to close the site, and do you tell Church & Dwight before the shift starts? (A.5.24, A.5.29)",
            "Team Leaders (WI / PH) - how do you confirm every agent can work from home before the shift? (A.5.29, A.6.3)",
            "Alta IT - what remote access capacity do you need for the whole site, and how do you check it? (A.8.20, A.5.29)",
            "Human Resources - what is the attendance and pay rule for staff who cannot work safely? (A.6.1, A.6.7)",
        ],
        "inject2_name": "WFH rollout, then a regional outage",
        "decision_b_name": "Hold coverage across the sites",
        "q2": [
            "Program Manager - do you move volume to the Belize and Manila teams, and what limits their hours? (A.5.29, A.5.30)",
            "Team Leaders (WI / PH) - who is on the critical list, and how do you reach agents who lost power? (A.5.29, A.8.6)",
            "Marketing & Communications - do you activate the inclement weather CXOne message, and who signs it off? (A.5.26)",
            "Executive Leadership - at what point is this a client service-level issue, and who talks to Church & Dwight? (A.5.24, A.5.20)",
        ],
        "clause_map": [
            {"decision": "Close the site", "control": "A.5.24 \u00b7 Incident management", "guidance": "Predefined authority for closure (27002 \u00a75.24)"},
            {"decision": "Work from home", "control": "A.5.29 \u00b7 Continuity planning", "guidance": "Remote working capacity is part of continuity (27002 \u00a75.29)"},
            {"decision": "Remote access", "control": "A.8.20 \u00b7 Networks security", "guidance": "Capacity and secure access for remote work (27002 \u00a78.20)"},
            {"decision": "Staff rules", "control": "A.6.1 / A.6.7 \u00b7 Screening & remote working", "guidance": "Clear rules for absent and remote staff (27002 \u00a76.1)"},
            {"decision": "Coverage across sites", "control": "A.5.30 \u00b7 ICT readiness", "guidance": "Shift volume to sites that are online (27002 \u00a75.30)"},
            {"decision": "Consumer message", "control": "A.5.26 \u00b7 Response to incidents", "guidance": "Approved inclement weather wording (27002 \u00a75.26)"},
        ],
        "hotwash": "If half of Neenah and the Manila floor went offline at the same time, who is left on the phones - and did we tell Church & Dwight before the shift, not after?",
        "highlights": [
            "The site was closed before the shift started and Church & Dwight was told the same morning",
            "Neenah agents moved to work from home with a check-in from their Team Leader",
            "Volume was moved to the sites that stayed online",
        ],
        "lessons": [
            "Work-from-home access is a continuity control, but capacity and testing are not yet checked at site level",
            "The critical list for a coverage shortage must be written before the event, not during it",
            "The inclement weather CXOne message needs pre-approved wording and a named approver",
        ],
        "actions": [
            {"item": "Test remote access capacity for a full site once a quarter (A.8.20, A.5.29)", "owner": "Alta IT"},
            {"item": "Publish the critical list and cross-site coverage rules (A.5.30)", "owner": "Team Leaders (WI / PH)"},
            {"item": "Pre-approve the inclement weather CXOne message (A.5.26)", "owner": "Marketing & Communications"},
            {"item": "Write the inclement weather call-off rule into the plan (A.5.29)", "owner": "Program Manager"},
        ],
        "next_step": "Cross-site coverage exercise at the next quarterly drill; inclement weather wording approved within 15 working days.",
        "curated": {
            "domain_highlights": {
                "activation": [
                    "The Program Manager can make the executive decision for the program and invoke work from home when a storm is forecast.",
                    "The team notifies Church & Dwight before the shift when possible and sends client updates every hour during an outage.",
                ],
                "coverage": [
                    "Everyone on the program has work-from-home access, tested during training and nesting.",
                    "A written critical-rep list and cross-site coverage rules are not yet in place.",
                ],
                "data integrity": [
                    "The exercise did not cover the manual intake form, sign-off, quality audit or CRM catch-up timing; add this to the BCP and the next exercise.",
                ],
                "technical": [
                    "The team would alert IT, assess how many agents are affected, and confirm the other site can carry the volume.",
                    "The client receives hourly updates; the Manila broadband fault has limited impact because that team covers different time zones.",
                ],
                "lesson": [
                    "The team is updating the BCP with a full internal contact list and printed offline copies for leaders at both sites.",
                    "The inclement weather call-off and attendance/pay rule with HR is not yet documented.",
                ],
            },
            "question_facts": [
                {"any": ["attendance", "pay rule", "work safely"], "speech": ["hr", "pay", "attendance"],
                 "text": "The standard rule requires an office return within an hour if home internet fails; for weather warnings the team would work with HR, and a written attendance and pay rule is not yet documented."},
                {"all": ["remote access"], "speech": ["cxone", "salesforce", "remote access", "vpn"],
                 "text": "Alta IT supports CXOne, Salesforce CRM, remote access and VPN; full-site remote capacity is not yet tested at site level."},
                {"all": ["confirm", "work"], "any": ["agent", "home"], "speech": ["work from home", "work-from-home", "wfh"],
                 "text": "Everyone on the program has work-from-home access, requested after training and tested from home; team leaders hold personal phone numbers for emergencies."},
                {"all": ["decides", "close"], "speech": ["corporate", "facilities", "facilit", "executive decision", "invoke work from home"],
                 "text": "Site closure is normally decided by corporate or facilities; the Program Manager can make the executive decision for the program and tell Church & Dwight before the shift when possible."},
                {"any": ["critical"], "speech": ["critical", "phone reps", "list of all reps", "do have a list"],
                 "text": "Phone reps are the critical reps. Team leaders hold a list of all reps, but a written critical-rep list and coverage rules are not yet documented."},
                {"all": ["lost power", "list"], "speech": ["critical", "phone reps", "list of all reps", "do have a list"],
                 "text": "Phone reps are the critical reps. Team leaders hold a list of all reps, but a written critical-rep list and coverage rules are not yet documented."},
                {"all": ["volume"], "any": ["beliz", "manila"], "speech": ["belize", "beliefs", "phones", "social media"],
                 "text": "Volume can move to Belize, which handles phones, chat, social media and offline channels; phone reps are the priority."},
                {"any": ["inclement weather"], "speech": ["subtitles", "scripted", "templates", "inclement weather", "weather message", "weather, message"],
                 "text": "The Program Manager and client liaison make a joint decision to activate the inclement weather message; CXOne templates are scripted and tested regularly."},
                {"all": ["weather"], "any": ["message", "cxone"], "speech": ["subtitles", "scripted", "templates", "inclement weather", "weather message", "weather, message"],
                 "text": "The Program Manager and client liaison make a joint decision to activate the inclement weather message; CXOne templates are scripted and tested regularly."},
                {"any": ["service-level", "service level"], "speech": ["service level", "hourly", "client", "escalat"],
                 "text": "The Program Manager talks to Church & Dwight when service levels or coverage are at risk, keeps the client informed in advance, and sends hourly updates."},
                {"all": ["talks", "church"], "speech": ["service level", "hourly", "client", "escalat"],
                 "text": "The Program Manager talks to Church & Dwight when service levels or coverage are at risk, keeps the client informed in advance, and sends hourly updates."},
                {"any": ["wfh", "regional outage"], "speech": ["regional", "outage", "philippines", "manila", "cross-train", "teams"],
                 "text": "The Philippines team covers different time zones, so the Manila broadband fault has limited impact. The team would alert IT, assess affected agents, and use cross-trained staff to cover."},
                {"any": ["site closed", "site is closed"], "speech": ["work from home", "work-from-home", "facilities", "facility", "site"],
                 "text": "The team agreed everyone can work from home and continue operations from the floor; the morning shift was due in 75 minutes and Belize was already online."},
                {"any": ["coverage short", "queue"], "speech": ["queue", "service level", "hourly", "weather"],
                 "text": "The team watches queue and service levels hourly, reports to Church & Dwight, and can activate the inclement weather CXOne message with client approval."},
            ],
        },
    },
    # ------------------------------------------------------------------ #
    # Scenario 3 - Loss of Salesforce CRM and Knowledge Base              #
    # ------------------------------------------------------------------ #
    {
        "title": "BCP 3 - Loss of Salesforce CRM and Knowledge Base", "category": BCP, "difficulty": "ADVANCED",
        "description": "CXOne telephony still works but the Salesforce CRM and knowledge base are down. Agents must capture consumer contacts on the manual SharePoint form until the CRM returns.",
        "profile": "Alta Resources running the Church & Dwight Consumer Relations program - inbound consumer care with Salesforce CRM case handling",
        "iso_scope": "Church & Dwight Consumer Relations program - case records, consumer data and product complaint handling",
        "systems": ["CXOne cloud telephony", "Salesforce CRM", "Consumer Relations knowledge base", "Salesforce-is-down SharePoint form", "Product complaint (ADE) records"],
        "setting": "Wednesday 10:05 CT. Agents report that Salesforce will not load. Calls are still arriving through CXOne and the knowledge base is not reachable either.",
        "injects": [
            {"time": "10:05", "title": "Salesforce is down",
             "detail": "Agents can take calls on CXOne but cannot open a case or the knowledge base. The queue keeps building and there is no record of the calls being answered."},
            {"time": "10:40", "title": "Manual form in use, and an adverse event",
             "detail": "The team starts the Salesforce-is-down form on SharePoint. An agent reports a consumer adverse event (ADE) that must be entered first, and one agent cannot open SharePoint."},
            {"time": "13:30", "title": "Outage to day two",
             "detail": "Alta IT says the outage will continue into tomorrow. The manual forms are piling up, and the plan requires every entry in the CRM within 2 business days."},
        ],
        "inject1_name": "Salesforce is down",
        "decision_a_name": "Switch to the manual form",
        "q1": [
            "Program Manager - do you implement the manual form process, and do you tell Church & Dwight now? (A.5.24, A.5.29)",
            "Team Leaders (WI / PH) - which agents take calls and which agents enter forms, and how do you set the split? (A.5.29, A.5.30)",
            "Alta IT - is SharePoint reachable for every agent, and what do you do for an agent who cannot open it? (A.8.13, A.5.29)",
            "Corporate Security & Compliance - how is consumer data kept safe on the manual form and the shared folder? (A.5.12, A.5.34)",
        ],
        "inject2_name": "Manual form in use, and an adverse event",
        "decision_b_name": "Protect the record and catch up",
        "q2": [
            "Corporate Security & Compliance - how is the adverse event (ADE) flagged and entered first? (A.5.24, A.5.20)",
            "Team Leaders (WI / PH) - who signs the forms, who audits them, and when is the electronic copy deleted? (A.5.29, A.8.15)",
            "Alta IT - what is the plan to enter the backlog within 2 business days, and who checks it? (A.5.29, A.8.16)",
            "Client Relations (Church & Dwight) - if the outage runs past 2 days, what alternate entry option does the client agree to? (A.5.20, A.5.29)",
        ],
        "clause_map": [
            {"decision": "Switch to manual", "control": "A.5.29 \u00b7 Continuity planning", "guidance": "Alternate processes for a system outage (27002 \u00a75.29)"},
            {"decision": "Manual form data", "control": "A.5.12 / A.5.34 \u00b7 Classification & privacy", "guidance": "Protect consumer data on paper and forms (27002 \u00a75.12)"},
            {"decision": "System availability", "control": "A.8.13 \u00b7 Information backup", "guidance": "Availability of case records (27002 \u00a78.13)"},
            {"decision": "ADE priority", "control": "A.5.24 / A.5.20 \u00b7 Incident & supplier agreements", "guidance": "Adverse event duties under the contract (27002 \u00a75.20)"},
            {"decision": "Sign-off and audit", "control": "A.8.15 \u00b7 Logging", "guidance": "Traceable entry and quality audit (27002 \u00a78.15)"},
            {"decision": "CRM catch-up", "control": "A.5.29 / A.8.16 \u00b7 Monitoring", "guidance": "Enter the backlog inside 2 business days (27002 \u00a75.29)"},
        ],
        "hotwash": "With no CRM and no knowledge base, what could an agent still do for a consumer - and how do we know every call got entered?",
        "highlights": [
            "Silent call handling stopped and the manual form started within the first hour",
            "The adverse event was flagged for first entry in the CRM",
            "The team agreed who signs and audits the manual forms before the electronic copy is deleted",
        ],
        "lessons": [
            "The manual form works, but agents must be able to open SharePoint when Salesforce is down",
            "The 2-business-day entry clock needs an owner and a daily count during the outage",
            "The adverse event rule must be on the form, not in the plan only",
        ],
        "actions": [
            {"item": "Test SharePoint form access from every site during the next outage drill (A.5.29, A.8.13)", "owner": "Alta IT"},
            {"item": "Print the ADE rule on the manual form and train agents on it (A.6.3, A.5.24)", "owner": "Team Leaders (WI / PH)"},
            {"item": "Assign the CRM catch-up owner and a daily backlog count (A.5.29)", "owner": "Program Manager"},
            {"item": "Agree the alternate entry option with Church & Dwight if the outage passes 2 days (A.5.20)", "owner": "Client Relations (Church & Dwight)"},
        ],
        "curated": {
            "domain_highlights": {
                "activation": [
                    "The Program Manager declared the outage and notified Church & Dwight inside the first hour.",
                ],
                "coverage": [
                    "Silent call handling stopped and the manual form started within the first hour.",
                ],
                "data integrity": [
                    "The adverse event was flagged for first entry in the CRM.",
                    "The team agreed who signs and audits the manual forms before the electronic copy is deleted.",
                    "The 2-business-day entry clock needs an owner and a daily count during the outage.",
                    "The adverse event rule must be on the form, not in the plan only.",
                ],
                "technical": [
                    "The manual form works, but agents must be able to open SharePoint when Salesforce is down.",
                ],
                "lesson": [
                    "The adverse event rule must be on the form, not in the plan only.",
                ],
            },
            "question_facts": [],
        },
        "next_step": "Manual-form drill within 30 days; catch-up plan and client alternate-entry option confirmed in the same window.",
    },
    # ------------------------------------------------------------------ #
    # Scenario 4 - Loss of Network Connectivity or VPN                   #
    # ------------------------------------------------------------------ #
    {
        "title": "BCP 4 - Loss of Network Connectivity or VPN", "category": BCP, "difficulty": "INTERMEDIATE",
        "description": "The Alta network and VPN go down. Agents cannot reach CXOne or Salesforce from the office, and the team must move to work from home and log in outside the Alta network.",
        "profile": "Alta Resources running the Church & Dwight Consumer Relations program - on-site and remote consumer care through cloud applications",
        "iso_scope": "Church & Dwight Consumer Relations program - network access, cloud applications and remote working",
        "systems": ["Alta network and VPN", "CXOne cloud telephony", "Salesforce CRM", "Consumer Relations SharePoint", "Remote access tokens"],
        "setting": "Thursday 12:10 CT. Agents on the Neenah floor lose access to every cloud application at once. The Manila team is offline too.",
        "injects": [
            {"time": "12:10", "title": "Network down",
             "detail": "Agents lose CXOne and Salesforce at the same moment. Alta IT confirms the network and VPN are down with no estimated recovery time. Consumer calls are not being offered."},
            {"time": "12:50", "title": "Whole floor offline",
             "detail": "Both the Neenah floor and the Manila team are offline. Some agents do not have their remote access token with them and the VPN is under heavy load from staff who are trying to reconnect."},
            {"time": "14:05", "title": "WFH working for some",
             "detail": "Agents who reached the cloud apps outside the Alta network are answering calls again. The rest are still waiting, and Church & Dwight asks how much of the day was lost."},
        ],
        "inject1_name": "Network down",
        "decision_a_name": "Move the work off the Alta network",
        "q1": [
            "Alta IT - what do you check first, what is the estimated recovery time, and who informs the team? (A.8.20, A.5.24)",
            "Program Manager - do you move agents to work from home, and who tells Church & Dwight? (A.5.29, A.5.24)",
            "Team Leaders (WI / PH) - how do you reach every agent while the network is down? (A.6.3, A.5.29)",
            "Executive Leadership - what is the severity of this outage, and who owns the recovery? (A.5.24)",
        ],
        "inject2_name": "Whole floor offline",
        "decision_b_name": "Restore, then return to the network",
        "q2": [
            "Alta IT - how do you control VPN load and prioritise the consumer care queue? (A.8.20, A.8.6)",
            "Team Leaders (WI / PH) - what do agents do when they have no remote access token with them? (A.5.29, A.6.3)",
            "Client Relations (Church & Dwight) - what does the client hear about the lost call time and any service-level impact? (A.5.20)",
            "Program Manager - what must be tested before the team returns to the office network? (A.8.8, A.5.29)",
        ],
        "clause_map": [
            {"decision": "Diagnose and recover", "control": "A.8.20 \u00b7 Networks security", "guidance": "Network availability and load control (27002 \u00a78.20)"},
            {"decision": "Work from home", "control": "A.5.29 \u00b7 Continuity planning", "guidance": "Work outside the affected network (27002 \u00a75.29)"},
            {"decision": "Agent contact", "control": "A.6.3 \u00b7 Awareness", "guidance": "Clear fallback steps for every agent (27002 \u00a76.3)"},
            {"decision": "VPN load", "control": "A.8.6 \u00b7 Capacity management", "guidance": "Capacity for remote access (27002 \u00a78.6)"},
            {"decision": "Client impact", "control": "A.5.20 \u00b7 Supplier agreements", "guidance": "Service-level reporting (27002 \u00a75.20)"},
            {"decision": "Return to the office", "control": "A.8.8 \u00b7 Technical vulnerability management", "guidance": "Verify access before returning (27002 \u00a78.8)"},
        ],
        "hotwash": "If the network went down now, how many agents could work from home within the hour - and how many have their token with them?",
        "highlights": [
            "Agents who reached the cloud applications outside the Alta network were back on calls within the hour",
            "The outage was reported to Church & Dwight with a single point of contact",
            "The team agreed a test list before returning to the office network",
        ],
        "lessons": [
            "Remote access tokens must be with agents, not in a desk drawer",
            "VPN capacity for a whole site working from home is not proven",
            "Agents need a fallback when cloud applications are reachable but the network is not",
        ],
        "actions": [
            {"item": "Issue every agent a remote access token to keep with them (A.5.29, A.8.20)", "owner": "Alta IT"},
            {"item": "Run a whole-site work-from-home load test (A.8.6, A.5.29)", "owner": "Alta IT"},
            {"item": "Publish the no-network fallback steps for agents (A.6.3)", "owner": "Team Leaders (WI / PH)"},
            {"item": "Add the lost-call-time report to the client update (A.5.20)", "owner": "Client Relations (Church & Dwight)"},
        ],
        "curated": {
            "domain_highlights": {
                "activation": [
                    "The outage was reported to Church & Dwight with a single point of contact.",
                ],
                "coverage": [
                    "Agents who reached the cloud applications outside the Alta network were back on calls within the hour.",
                    "VPN capacity for a whole site working from home is not proven.",
                ],
                "data integrity": [
                    "The manual intake form and CRM catch-up steps were not exercised in this scenario; add them to the next drill.",
                ],
                "technical": [
                    "The team agreed a test list before returning to the office network.",
                    "Remote access tokens must be with agents, not in a desk drawer.",
                    "Agents need a fallback when cloud applications are reachable but the network is not.",
                ],
                "lesson": [
                    "Remote access tokens must be with agents, not in a desk drawer.",
                ],
            },
            "question_facts": [],
        },
        "next_step": "Work-from-home load test in the next quarter; token issue to the whole team within 20 working days.",
    },
    # ------------------------------------------------------------------ #
    # Scenario 5 - Cyber Incident                                         #
    # ------------------------------------------------------------------ #
    {
        "title": "BCP 5 - Cyber Incident at Alta", "category": BCP, "difficulty": "ADVANCED",
        "description": "A security incident hits Alta's own systems. Church & Dwight systems and the cloud applications (CXOne, Salesforce, Teams) still work, but the client must be notified in writing within 24 hours.",
        "profile": "Alta Resources running the Church & Dwight Consumer Relations program - client systems accessed from the Alta technology environment",
        "iso_scope": "Church & Dwight Consumer Relations program - Alta internal systems, consumer data and client cloud applications",
        "systems": ["CXOne cloud telephony", "Salesforce CRM", "Alta internal network and file shares", "Microsoft Teams", "Alignment and scheduling tools"],
        "setting": "Saturday 07:40. Alta IT detects ransomware on an internal Alta server. The Neenah office is closed and the on-call Program Manager is alerted.",
        "injects": [
            {"time": "07:40", "title": "Ransomware on an Alta server",
             "detail": "Alta IT confirms ransomware on an internal Alta server. They have isolated it. CXOne and Salesforce run outside the Alta environment and are not affected. Consumer data may have been on the server."},
            {"time": "09:00", "title": "Which data was on it",
             "detail": "Alta IT finds consumer case records and a manual form file on the affected server. The teams are due online on Monday morning and Church & Dwight has not been told yet."},
            {"time": "10:15", "title": "The 24-hour clock",
             "detail": "Corporate Security confirms the incident is a reportable Security Incident. The Master Agreement requires written notice to Church & Dwight without delay and no later than 24 hours after awareness."},
        ],
        "inject1_name": "Ransomware on an Alta server",
        "decision_a_name": "Contain and assess",
        "q1": [
            "Alta IT - what have you isolated, and which Alta systems and consumer data are in scope? (A.5.25, A.5.26)",
            "Corporate Security & Compliance - is this a Security Incident under the Master Agreement, and who sends the notice? (A.5.24, A.5.34)",
            "Program Manager - do you keep the care teams online through CXOne and Salesforce on Monday, and on what conditions? (A.5.29, A.8.13)",
            "Executive Leadership - who leads the incident, and who speaks for Alta? (A.5.24, A.5.26)",
        ],
        "inject2_name": "Which data was on it",
        "decision_b_name": "Notify and prove it",
        "q2": [
            "Corporate Security & Compliance - what goes in the written notice, and do you meet the 24-hour limit? (A.5.24, A.5.34)",
            "Client Relations (Church & Dwight) - who calls the client contact, and what is the update cadence after the notice? (A.5.20)",
            "Alta IT - what evidence do you preserve for the forensic review, and who has custody? (A.5.28, A.8.15)",
            "Program Manager - which Alta systems stay offline until they are tested, and when do the teams go back to work as normal? (A.5.29, A.8.8)",
        ],
        "clause_map": [
            {"decision": "Contain the incident", "control": "A.5.25 \u00b7 Incident assessment", "guidance": "Assess and contain without delay (27002 \u00a75.25)"},
            {"decision": "Written client notice", "control": "A.5.24 \u00b7 Incident management", "guidance": "Predefined notification authority (27002 \u00a75.24)"},
            {"decision": "Consumer data", "control": "A.5.34 \u00b7 Privacy and PII", "guidance": "Protect personal data in the incident (27002 \u00a75.34)"},
            {"decision": "Keep serving", "control": "A.5.29 \u00b7 Continuity planning", "guidance": "Cloud applications run outside Alta (27002 \u00a75.29)"},
            {"decision": "Evidence", "control": "A.5.28 \u00b7 Evidence collection", "guidance": "Preserve evidence with chain of custody (27002 \u00a75.28)"},
            {"decision": "Return to normal", "control": "A.8.8 \u00b7 Technical vulnerability management", "guidance": "Test systems before restoring them (27002 \u00a78.8)"},
        ],
        "hotwash": "The incident was in Alta's systems, not Church & Dwight's - and the clock to notify the client still started the moment we became aware. Did everyone agree on when that was?",
        "highlights": [
            "The affected server was isolated and the cloud applications kept serving consumers",
            "The written notice to Church & Dwight went out inside the 24-hour window",
            "The team agreed which Alta systems stay offline until they are tested",
        ],
        "lessons": [
            "Consumer data stored on Alta internal servers must be inventoried before an incident",
            "The 24-hour notice rule and the two privacy mailboxes must be on the wall of every Team Leader",
            "Evidence preservation and custody need an owner from the first hour",
        ],
        "actions": [
            {"item": "Inventory consumer data held on Alta internal systems (A.5.12, A.5.34)", "owner": "Corporate Security & Compliance"},
            {"item": "Publish the 24-hour notice rule and the privacy mailbox list (A.5.24)", "owner": "Corporate Security & Compliance"},
            {"item": "Name the evidence custody owner for security incidents (A.5.28)", "owner": "Alta IT"},
            {"item": "Confirm with Church & Dwight that the care teams stay online during an Alta incident (A.5.29, A.5.20)", "owner": "Program Manager"},
        ],
        "curated": {
            "domain_highlights": {
                "activation": [
                    "The written notice to Church & Dwight went out inside the 24-hour window.",
                    "The 24-hour notice rule and the two privacy mailboxes must be on the wall of every Team Leader.",
                ],
                "coverage": [
                    "Care coverage was maintained by keeping the cloud applications online during the incident.",
                ],
                "technical": [
                    "The affected server was isolated and the cloud applications kept serving consumers.",
                    "The team agreed which Alta systems stay offline until they are tested.",
                ],
                "data integrity": [
                    "Consumer data stored on Alta internal servers must be inventoried before an incident.",
                    "Evidence preservation and custody need an owner from the first hour.",
                ],
                "lesson": [
                    "Evidence preservation and custody need an owner from the first hour.",
                ],
            },
            "question_facts": [],
        },
        "next_step": "Security notice tabletop at the next quarterly drill; data inventory complete within 30 days.",
    },
]


# ---------------------------------------------------------------------------
# BCP-specific AAR rules moved out of analyzer.py so the analyzer stays
# generic. These are consumed via curated_for_scenario() for BCP exercises.
# ---------------------------------------------------------------------------
BCP_ASR_FIXES = [
    [r"\bincrement\s+(?:weather|met\s*brother|met\s*her|whether)\b", "inclement weather"],
    [r"\bchurch\s*(?:and|in|n|&)?\s*(?:white|dwight)\b", "Church & Dwight"],
    [r"\bturkey\s+dwight\b", "Church & Dwight"],
    [r"\bcx\s*(?:one|1)\b", "CXOne"],
    [r"\bdelafany\b", "telephony"],
    [r"\bv[\s-]*[nm]\b", "VPN"],
    [r"\bk[\s-]*t[\s-]*b\b", "tabletop"],
    [r"\bemblemen\b", "implement"],
    [r"\bcrowd\s+rules\b", "ground rules"],
    [r"\bfor\s+civilities\b", "for facilities"],
    [r"\b(?:the\s+)?nina\s+(?:site|area|side|oldidge)\b", "the Neenah site"],
    [r"\bthe\s+ninus\b", "the Neenah site"],
    [r"\binna\s+beliefs\b", "Neenah and Belize"],
    [r"\bintract\b", "inject"],
    [r"\bjack\s+one\b", "inject one"],
    [r"\bthe\s+qs\s+building\b", "the queue is building"],
    [r"\brepartlet\b", "report it"],
    [r"\bout-home\b", "work-from-home"],
    [r"\bshouldn't\s+anything\s+ever\s+happen\b", "should anything ever happen"],
]

BCP_DOMAIN_RULES = [
    {"keys": ["activation and notification"],
     "terms": ["notify", "notification", "alert", "client", "escalat", "approv", "activ",
               "hourly", "communicat", "inform", "weather message"],
     "actions": [
        {"item": "Document who can close a site, the client notification clock and the "
                 "escalation trigger in the BCP; name an alternate decision-maker and brief both teams.",
         "type": "Corrective", "owner": "Program Manager", "target": "0\u201330 days",
         "due": "30 days", "framework_focus": "ISO/IEC 27001:2022 A.5.24, A.5.29",
         "evidence": "Updated BCP section, client contact list and briefing record."}]},
    {"keys": ["coverage and alternate process", "coverage and alternate"],
     "terms": ["work from home", "wfh", "coverage", "critical", "cross-train", "cross train",
               "volume", "team chat", "teams", "phone", "agents", "reps", "site", "staffing"],
     "actions": [
        {"item": "Publish the critical-rep list and cross-site coverage rules for phone, "
                 "chat, social media and offline channels.",
         "type": "Corrective", "owner": "Team Leaders (WI / PH)", "target": "0\u201330 days",
         "due": "30 days", "framework_focus": "ISO/IEC 27001:2022 A.5.30, A.5.29",
         "evidence": "Published critical-rep list, coverage roster and owner sign-off."},
        {"item": "Write the inclement weather call-off, attendance and pay rule with HR into the BCP.",
         "type": "Preventive", "owner": "Human Resources", "target": "0\u201330 days",
         "due": "30 days", "framework_focus": "ISO/IEC 27001:2022 A.6.1, A.6.7",
         "evidence": "Approved BCP rule, HR confirmation and team briefing record."},
        {"item": "Test work-from-home access and remote capacity for a full site once a quarter.",
         "type": "Preventive", "owner": "Alta IT", "target": "30\u201390 days",
         "due": "90 days", "framework_focus": "ISO/IEC 27001:2022 A.8.20, A.5.29",
         "evidence": "Capacity test plan, test results and review log at management review."}]},
    {"keys": ["data integrity and catch-up", "data integrity and catch"],
     "terms": ["manual", "form", "ticket", "crm", "salesforce", "sign-off", "sign off", "audit",
               "catch-up", "catch up", "quality", "data entry", "spreadsheet", "document"],
     "actions": [
        {"item": "Add the manual intake form, sign-off and CRM catch-up timing for a weather "
                 "event to the BCP and run a desktop check with both sites.",
         "type": "Corrective", "owner": "Program Manager", "target": "30\u201360 days",
         "due": "60 days", "framework_focus": "ISO/IEC 27001:2022 A.5.33, A.8.13",
         "evidence": "Approved form, sign-off record, catch-up plan and desktop check notes."}]},
    {"keys": ["technical recovery"],
     "terms": ["cxone", "cx1", "salesforce", "remote access", "vpn", "it team", "ticket",
               "restore", "recover", "outage", "system", "power", "broadband", "laptop", "equipment"],
     "actions": [
        {"item": "Add the CXOne and Salesforce escalation path, recovery-time targets and "
                 "return-to-normal test list to the BCP; schedule a recovery drill.",
         "type": "Preventive", "owner": "Alta IT", "target": "30\u201360 days",
         "due": "60 days", "framework_focus": "ISO/IEC 27001:2022 A.8.20, A.8.13, A.5.29",
         "evidence": "Updated escalation contacts, recovery targets, drill record and sign-off."}]},
    {"keys": ["lessons learned and capa"],
     "terms": ["after-action", "after action", "lesson", "review", "update", "owner", "bcp",
               "report", "training", "drill", "test", "action", "capa"],
     "actions": [
        {"item": "Review and update the BCP after this exercise, confirm the printed offline "
                 "contact lists at both sites, assign owners and dates, and track closure.",
         "type": "Corrective", "owner": "Program Manager", "target": "0\u201330 days",
         "due": "30 days", "framework_focus": "ISO/IEC 27001:2022 Clause 10.2, A.5.29",
         "evidence": "Revised BCP, offline contact lists, CAPA register and closure evidence."}]},
]

BCP_CURATED_DEFAULT = {
    "asr_fixes": BCP_ASR_FIXES,
    "domain_rules": BCP_DOMAIN_RULES,
}
