# 20-minute review · Hinglish notes

| Time | Kya dikhaana hai | Kya explain karna hai |
|---|---|---|
| 0–3 min | Demo video ya dispatch replay | 10 visits, 3 technicians aur 4 waitlist customers. Call ke baad booking, reason aur audit milte hain. |
| 3–7 min | V10 aur extracted JSON | Hindi reply ke teen fields dekho. Graph decide karta hai kaunsa agent agla step lega. LangChain prompt aur output schema model ke jawab ko validate karte hain. |
| 7–10 min | V03, V06, V07, V08 | Palat kar mana karna cancellation ka final consent nahi hai. Burning smell urgent handoff hai. Exact price unknown hai. Opt-out future calls rokta hai. |
| 10–14 min | V09 aur W01 | Purani booking release hui. Isi time ko pehle se accept karne wale waitlist customer ko rank order mein liya. Primary key double booking rokta hai. |
| 14–17 min | SQL, Mongo aur tests | Relational booking ko transaction chahiye. Transcript ki shape badal sakti hai. Mongo down ho toh SQL outbox retry sambhalta hai. |
| 17–20 min | Integration page aur traces | Success mein node path dikhao. Failed trace jaan-bujh kar unknown visit bhejta hai. Rollback ke baad koi aadhi booking save nahi hoti. |

## Khud se karke dekho

1. Ek fresh local database par V05 ko 16:00 ke liye reschedule karo. Pehle SQL schedule dekho, phir move aur waitlist promotion check karo.
2. Ek baar supported FAQ pucho: "What is the inspection fee?" Phir details do. Final repair price wale case se compare karo.
3. Opt-out ke baad usi visit par naya call attempt karo. Transcript khaali aur outcome suppressed kyon hai, code mein dikhao.
4. Do baar wahi demo chalao. Event ID ke kaaran duplicate booking aur audit nahi banenge.
5. Agar interviewer scale pooche: abhi ek chhote dispatch batch ke liye ek SQL lock hai. Bade system mein day/service-area ke hisaab se lock partition karna hoga. Model call ko SQL transaction ke baahar stage karke commit par booking version dobara check karo.

## Decisions to be ready to defend

- Cancellation alone releases a slot immediately. Ambiguous statements preserve the original reservation.
- Four discrete service windows start at 09:00, 11:00, 14:00 and 16:00. The text demo handles tomorrow's slots only. An explicit request for another day needs review.
- The waitlist contains customers who already accepted one window. Promotion can therefore book the matching slot without a second availability assumption.
- The actual model is optional for a deterministic replay. Say which mode you ran. Hosted LangSmith links are produced using the submitter's own account.
