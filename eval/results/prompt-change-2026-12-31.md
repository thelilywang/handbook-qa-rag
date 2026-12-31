# Three questions before and after the prompt change

Run once each on 2026-12-31, before at 14:09 and after at 14:10 Taipei time. The required content of the
questions was changed first, then the old prompt was run, and only then was the prompt edited. For all
three, the needed passages were among the six the model received.

**Result: 1 of 3 passed before, 2 of 3 after.** "Pass" only means that the needed words and document are
there. Read the answers: the last question still leaves out returning equipment, and the new phishing
answer calls the response team "approvers", which no passage says.

The full runs that followed show that one run per question was not enough to judge: the phishing question
was asked four more times with the new prompt, and none of those answers gave the deadline
([all answers](answers-2026-12-31-new-prompt.md)).

## Before

### I clicked a link in a phishing email. What should I do?

Pass: no. Needs: itservicedesk@gsa.gov, hour. Status `answered`, vector search, gemini-3.5-flash-lite, tried 1, 59 output tokens, 1.4 s.

```
Send an email to itservicedesk@gsa.gov and devops@gsa.gov, including "Security Incident" in the subject line along with a brief description of the issue [1].
```

### Who approves a conference I want to attend?

Pass: yes. Needs: supervisor, Training & Events Lead. Status `answered`, vector search, gemini-3.5-flash-lite, tried 1, 68 output tokens, 1.9 s.

```
Your supervisor may review or discuss the request with you before further approvals [1]. Additionally, an SF-182 only needs one approval [4], and the Training & Events Lead provides a final review of the SF-182 [4].
```

### What should I do on my last day before leaving TTS?

Pass: no. Needs: equipment. Status `answered`, vector search, gemini-3.5-flash-lite, tried 2, 63 output tokens, 2.6 s.

```
If you are leaving the federal government, your final day at TTS must be worked in full, unless you have worked the majority of your final pay period [2]. Additionally, your last day cannot be a federal holiday [3].
```

1 of 3 passed.

## After

### I clicked a link in a phishing email. What should I do?

Pass: yes. Needs: itservicedesk@gsa.gov, hour. Status `answered`, vector search, gemini-3.5-flash-lite, tried 1, 135 output tokens, 4.2 s.

```
If you clicked on a link in a phishing email, you should report it to GSA's Incident Response (IR) team [1]. Steps: 1. Send an email to itservicedesk@gsa.gov and devops@gsa.gov [1]. 2. Include "Security Incident" in the subject line along with a brief description of the issue [1]. Approvers: GSA's Incident Response team, GSA IT [1][3]. Deadlines: Notify GSA IT within 1 hour of a suspected incident [3].
```

### Who approves a conference I want to attend?

Pass: yes. Needs: supervisor, Training & Events Lead. Status `answered`, vector search, gemini-3.5-flash-lite, tried 1, 220 output tokens, 1.6 s.

```
Your supervisor is involved in the approval process, as they may want to discuss the request with you [1] and their name should auto-populate on your SF-182 [4]. Additionally, the Training & Events Lead provides a final review and approval [4]. 

Steps, approvers, and deadlines:
- Step: Submit the initial request form [1].
- Step: Connect and discuss with your supervisor [1].
- Approver: Supervisor [1][4].
- Step: Generate and submit an SF-182 in OLU [4].
- Approver: Training & Events Lead [4].
- Deadline: The Training & Events Lead will provide a final review within 2 business days of receiving the SF-182 and any other required information [4]. The review and approval timelines vary by request type, ranging from five to ten days in advance up to five to six weeks in advance [2].
```

### What should I do on my last day before leaving TTS?

Pass: no. Needs: equipment. Status `answered`, vector search, gemini-3.5-flash-lite, tried 1, 79 output tokens, 1.6 s.

```
If you are leaving the federal government, your final day at TTS must be worked in full, unless you have worked the majority of your final pay period; then you are eligible to take leave for part of your final day [2]. Additionally, your last day at TTS cannot be a federal holiday [3].
```

2 of 3 passed.
