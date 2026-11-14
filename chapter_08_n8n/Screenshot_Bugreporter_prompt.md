


Screenshot to Bug Reporter
Manual QA
🔴 Problem

Bug reporting is tedious and inconsistent

📥 Input:
UI Screenshot, Error Logs
↓
📤 Output:
Jira Bug with Steps to Reproduce
What it does

Analyzes a screenshot of a bug and drafts a complete bug report, including visual details.

👤 Helpful For

Testers who need to file bugs quickly without typing out every visual detail.

🔧 Implementation Guide
n8n
Webhook Trigger (image upload) → OpenAI Vision Node → Structured Output Parser → Jira Node (create issue)



Here is the problem statement which I want to build. I want you to build an n8n workflow that performs this: a screenshot‑to‑bug‑reporter, where I will be uploading an image. What you will do is connect to a Git repo and create a bug report automatically in that project.

put this file in the  agent folder-
08_screenshot_Bugreporter_AIAgent.json
Let me know what is the plan in the plan.md file in the agent directory of the chapter 08_n8n

For lightweight UI and vercel
“@chapter_08_n8n/Agents/09_Screenshot_To_Bug_Reporter_AIAgent_UI.json can you please prepare a UI in the vercel for this, I want my light mode person ui of the my company here in the /ui_screenshotbugAIAgent and upload to vercel also.”