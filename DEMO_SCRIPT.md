# 60 second demo script

## Before you record

1. Start the app and wait for the "is ready" line.
2. Run `.venv\Scripts\python manage.py reset`.
3. Open two browser windows at 1280x720, zoom 100%, bookmarks bar hidden:
   - **Window A:** http://localhost:8000
   - **Window B:** http://localhost:8000/dashboard, logged in, first lead selected
4. Wait one full minute after your last rehearsal. Groq's free plan limits messages per minute.
5. Turn on Do Not Disturb.

Type at a normal speed and cut the pauses when you edit. The AI usually replies in 1 to 2 seconds.

## Shots

| Time | Window | Do this | Caption on screen |
|---|---|---|---|
| 0:00 to 0:04 | A | Hold on the landing page. | An AI chatbot that answers customers and captures leads |
| 0:04 to 0:12 | A | Click the question box, type **How much is teeth whitening?** and press Enter. | A visitor asks a question |
| 0:12 to 0:18 | A | When the answer appears, click **Source: Prices, Teeth whitening** to open it. | Answers come from your own documents |
| 0:18 to 0:22 | A | Click **Request a visit**. | It turns questions into leads |
| 0:22 to 0:33 | A | Type **Sara Khan**, Enter. Type **sara.khan@example.com**, Enter. Click **Teeth whitening**. Type **Tomorrow at 3 pm**, Enter. | One question at a time, every answer checked |
| 0:33 to 0:36 | A | Click **Yes, save**, then switch to window B straight away. | Nothing is saved without consent |
| 0:36 to 0:44 | B | Do not touch anything. The lead is at the top and the timeline lights up. | Scored, summarised and drafted automatically |
| 0:44 to 0:48 | B | Point at the **Hot** badge and the reason beside it, then the alert at the bottom. | The owner is alerted at once |
| 0:48 to 0:53 | B | Scroll the draft, then click **Approve and send**. | You approve every message |
| 0:53 to 0:57 | A | Close the chat, reopen the page, ask **Kya aap itwar ko khule hain?** | Replies in the customer's language |
| 0:57 to 1:00 | A | Hold on the answer. | Works on any website. Message me to get yours. |

## Notes

- The automation takes about 1 to 3 seconds, so switch windows quickly. To be sure you catch it, record both windows side by side and zoom in while editing.
- The dashboard shows **Simulated** beside email and webhook steps until you add real settings. Leave the label visible, or connect a real inbox before recording. Do not say an email was sent when it was simulated.
- If the chat says it cannot look something up right now, you have reached the Groq limit. Wait a minute and retake the shot.

## Optional extra clip: Try it with your business

1. Open http://localhost:8000/try
2. Type the address of a website you own or have permission to show, then click **Read website**.
3. When the chat opens, click the first suggested question.

Caption: **See it answer for your business in about a minute**

Test the website first. Sites that need JavaScript to show their text will not work.
