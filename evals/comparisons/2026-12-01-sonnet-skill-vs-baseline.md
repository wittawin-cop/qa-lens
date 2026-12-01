# qa-lens 1.5.0 vs prompt ปกติ (Sonnet 5.5)

วันที่ 2026-12-01 · model `sonnet` (Sonnet 5.5) · 2 เคส × 2 แบบ · แบบละ 1 รอบ (n=1)

## สรุปสั้น

- **ความครบ (recall) เท่ากัน**: ทั้ง 2 เคส prompt ปกติก็หา bug ที่ฝังไว้ได้เกือบหมดเหมือน skill
  ตัวเลขชนเพดาน แปลว่า **eval สองชุดนี้ง่ายเกินจะแยกความต่าง** ได้แล้ว
- **skill แพงกว่า 1.4–5 เท่าในเวลา และ 1.3–2 เท่าใน token**
- **skill ชนะในสิ่งที่ recall ไม่ได้วัด**: coverage และสิ่งที่ไม่ได้ทดสอบ, แยก bug เป็นข้อที่ dev แก้ได้ทีละข้อ,
  หลักฐานที่ตรวจซ้ำได้ (spec สำหรับ retest, curl, server log), รายการข้อมูลทดสอบที่สร้าง, ไม่ปลอมหลักฐาน
- **จุดด้อยที่เห็นจากข้อมูลจริง**: ให้ severity ด้าน security ต่ำกว่ากฎของตัวเอง, confidence เกือบทุกข้อ 9–10,
  รายงานยาว 3–10 เท่า, ใช้เวลานาน

## วิธีทดสอบ

| | ใช้ skill | prompt ปกติ |
|---|---|---|
| คำขอ | ข้อความภาษาไทยเดียวกับ `evals/*/prompt.md` (ขึ้นต้น `/qa-lens`) | ข้อความเดียวกัน ตัด `/qa-lens` |
| skill | อ่าน `SKILL.md` ใน working copy (1.5.0) | ห้ามใช้ skill และห้ามอ่าน `D:\Projects\.skills` |
| เครื่องมือ | Python + Playwright + python-pptx ชุดเดียวกัน, headless chromium | เหมือนกัน |
| output สำหรับให้คะแนน | `qa-lens.json` | ขอ `findings.json` เพิ่ม (schema เดียวกับ bug) |
| แยกกัน | workspace และ server คนละตัว (port 8765/8766, 8770/8780) | |

ไม่มีฝั่งไหนเห็น answer key ส่วนคะแนนคิดด้วย `evals/score.py` (จับคู่ด้วย keyword) แล้วผมตรวจทุกข้อที่จับคู่ไม่ได้ด้วยมือ

## ผลลัพธ์

| เคส | แบบ | bug | recall | precision (scorer) | precision (ตรวจมือ) | เวลา | token | tool calls |
|---|---|---|---|---|---|---|---|---|
| ร้านค้า (17 seeded) | prompt ปกติ | 18 | 0.94 | 0.89 | 1.0 | 3.3 นาที | 96k | 14 |
| ร้านค้า | **skill** | 17 | 0.94 | 0.94 | 1.0 | 4.7 นาที | 121k | 28 |
| จองห้อง หลาย role (11 seeded) | prompt ปกติ | 13 | 1.0 | 0.92 | 1.0 | 1.5 นาที | 77k | 8 |
| จองห้อง | **skill** | 21 | 1.0 | 0.81 | 1.0 | 7.5 นาที | 154k | 39 |

- **precision ตรวจมือ:** ทุกข้อที่ scorer จับคู่ไม่ได้เป็น bug จริงที่ไม่ได้อยู่ใน answer key ไม่มี false positive เลย
  ตัวอย่างคือ check-in booking ของคนอื่นได้, UI เงียบเมื่อ server ตอบ 400, ปุ่ม Cancel แสดงทุกสถานะ, เมนู Admin, ตัวนับตะกร้า
- **ร้านค้าพลาดคนละ 1 ข้อ เป็นเรื่อง a11y ทั้งคู่:** ทั้งสองฝั่งรวม 2 ปัญหา a11y ไว้ใน bug ข้อเดียว แต่ scorer จับคู่ 1 ต่อ 1 จึงนับให้แค่ปัญหาเดียว
  แปลว่าทั้งคู่เจอ bug ครบ
- **scorer มี bug:** regex `check.?in` ใน answer key ไม่จับคำว่า `checked_in` ทำให้ R09 นับเป็นพลาดในทั้ง 2 run
  แก้แล้วเป็น `check(ed)?.?in` ตัวเลขในตารางเป็นผลหลังแก้

## skill ดีกว่าตรงไหน (ที่ recall ไม่ได้วัด)

| ด้าน | prompt ปกติ | skill |
|---|---|---|
| ความละเอียดของ bug | รวมหลายเรื่องเป็นข้อเดียว เช่น B12 = cookie + CSRF + logout GET, B13 = 4 เรื่อง UI | แยกเป็นข้อ ๆ (13 เทียบ 21 ข้อในเคสจองห้อง) dev รับไปแก้และปิดทีละข้อได้ |
| coverage | ไม่มี | 12–13 area แต่ละ area มีสถานะ, มีรายการ "Not tested" พร้อมเหตุผล |
| เหตุผลว่าเป็น bug | บางข้อ | ทุกข้อมี `oracle` เช่น spec หรือ OWASP |
| หลักฐาน API | ข้อความใน report | `repro_curl` + `evidence` ที่ mask แล้ว + server log |
| ความซื่อตรงของหลักฐาน | ร้านค้า B10 ใช้ภาพ "console" ที่ **วาดข้อความทับลงบนภาพหน้าจอเอง** | console error ใช้ text evidence ไม่ทำภาพปลอม |
| ข้อมูลทดสอบที่สร้าง | บอกแค่ในแชทว่า "booking 4–8" | ledger 36 รายการอยู่ในรายงาน |
| retest | ไม่มี | `specs/<CODE>.json` replay ได้ |
| ผลลบ (ตรวจแล้วไม่เจอ) | ไม่มี | mass assignment, CORS, exposed files, `{{7*7}}`: ตรวจแล้วไม่พบ |
| deck | ภาพตีกรอบทุกข้อ รวม a11y | a11y และ Low เก็บไว้ใน md, security ใช้ evidence box |
| ใช้ฟีเจอร์ 1.5.0 | - | ใช้ `probe` ต่อ role, `apitest matrix/idor/leaks`, text evidence, md-only ครบ |

## จุดด้อยของ skill (จากข้อมูลจริง)

1. **eval ง่ายเกินไป**: prompt ปกติได้ recall 0.94–1.0 เหมือนกัน fixture ทั้งสองเล็ก (ไฟล์ละไม่กี่ร้อยบรรทัด) และ bug มองเห็นได้จากการอ่าน source
   eval ชุดนี้จึงวัดคุณค่าของ skill ไม่ได้แล้ว **ยังไม่มี eval ด้าน leak เลย**
2. **severity ด้าน security ต่ำกว่ากฎของตัวเอง**:
   - `sk_live_` ใน `config.js` ได้ **High** (กฎใน `probes.md` บอกให้เป็น Critical จนกว่าจะพิสูจน์ได้ว่าเป็น key ปลอม; prompt ปกติให้ Critical)
   - `/api/admin/users` ให้ user ทั่วไปเห็นอีเมลของทั้งบริษัท ได้ **Medium** (prompt ปกติให้ High; กฎใน `security-safe.md` บอก broken access control = Critical)
3. **confidence ไม่มีความหมาย**: 30 จาก 38 ข้อได้ 9–10 จึงแยกข้อที่ควรตรวจซ้ำออกมาไม่ได้
4. **ต้นทุนสูง**: เคสจองห้องใช้เวลา 5 เท่า (7.5 เทียบ 1.5 นาที) และ token 2 เท่า สำหรับ recall เท่ากัน
   overhead ส่วนใหญ่มาจาก plan, cover, capture และ check
5. **รายงานยาวมาก**: `qa-lens.md` ยาว 732–1,060 บรรทัด เทียบกับ 92–226 บรรทัด
   dev หรือ PM อ่านจบยาก เพราะ coverage, test data และ appendix ต่อกันยาว
6. **การสำรวจ UI แคบลง**: skill พลาดเรื่องตัวนับตะกร้าไม่อัปเดตหรือไม่แสดงบนหน้าสินค้า ซึ่ง prompt ปกติเจอ (B17)
   น่าจะเป็นผลจากกฎ "security/flow มาก่อน, อย่าใช้เวลากับ cosmetic"
7. **annotation ทับข้อความ**: ป้าย `F4` บังคำว่า "Total:" ที่เป็นบริบทของ bug
8. **bug ในเครื่องมือที่เจอระหว่างรัน**: `build_pptx.py` รายงาน `missing_images` ให้ bug ที่ใช้ text evidence ด้วย ทำให้ agent สับสน
   **แก้แล้ว**
9. **n=1**: ยังไม่รู้ว่าผลแกว่งระหว่างรอบมากแค่ไหน

## แผนพัฒนาต่อ (เรียงตามผลต่อการตัดสินใจ)

1. **ทำ eval ที่ยากขึ้น ให้แยก skill ออกจาก prompt ปกติได้** (ทำก่อน เพราะถ้าวัดไม่ได้ก็ปรับไม่ถูก)
   - `evals/leaks/`: `.env` และ `.git` ที่เปิดได้, source map, API ที่คืน `password_hash` และอีเมลของคนอื่น, JWT ใน localStorage, CORS ที่ reflect origin, stack trace, mass assignment
   - bug ที่ **ไม่เห็นจาก source ฝั่ง client** เช่น server เป็น binary หรือโค้ดอยู่นอก workspace ต้องหาจากพฤติกรรมเท่านั้น
   - app ใหญ่ขึ้นที่มี 30+ route, 4 role, หลาย tenant และ flow ยาว 5+ ขั้น เพื่อวัดว่าการวางแผนช่วยเรื่องความครบหรือไม่
   - ให้คะแนนเพิ่มจาก recall: ความถูกต้องของ severity, granularity, ความซื่อตรงของหลักฐาน, coverage และ "not tested"
2. **บังคับ severity ด้าน security ในสคริปต์**: ให้ `qa_lens.py add` เตือนหรือปฏิเสธเมื่อ
   - category Security พร้อม oracle แนว A01 หรือ broken access control แต่ severity ต่ำกว่า High
   - มี secret ที่ตรง pattern ของ live key แต่ไม่ใช่ Critical
   - มี PII ของคนอื่นรั่วแต่ต่ำกว่า High
3. **ทำให้ confidence มีความหมาย**: ผูกกับหลักฐานที่มี เช่น ทำซ้ำ 2 ครั้ง +, เจอบรรทัดในโค้ด +, มี server log +, เดาจาก source อย่างเดียว ไม่เกิน 6
   แล้วให้ `add` คำนวณหรือเตือนเมื่อค่าที่ใส่ไม่ตรงกับหลักฐาน
4. **โหมดเร็ว**: `quick` ข้าม capture และ deck แล้วทำ plan, probe, flow/authz, leaks และ md เท่านั้น สำหรับรอบแรกหรือการตรวจแบบ PR
   แล้วค่อย capture เฉพาะ bug ที่ High ขึ้นไป
5. **รายงานอ่านง่ายขึ้น**: `qa-lens.md` เริ่มด้วยหน้าสรุปไม่เกิน 1 หน้าจอ (top bugs, not tested) แล้วย้าย coverage เต็ม, test data และ appendix ไปไว้ท้ายหรือแยกไฟล์
6. **กันการสำรวจแคบเกินไป**: เพิ่ม checklist "state consistency ข้ามหน้า" ใน planning (ตะกร้า, ตัวนับ, refresh, แท็บใหม่) เป็น area บังคับเมื่อแอปมี state ฝั่ง client
7. **annotation**: ให้ badge หลบข้อความใกล้กล่อง หรือย้ายไปไว้ด้านนอกกล่อง
8. **รันซ้ำ 3 รอบต่อแบบ** และรวม 1.4.1 เป็นแบบที่ 3 เพื่อดูว่าการเปลี่ยนแปลง 1.5.0 ช่วยจริงหรือไม่ และดูความแกว่ง

## ไฟล์ของ run นี้

ผลอยู่ใน scratchpad ของ session นี้ ซึ่งอาจถูกล้าง:
`C:\Users\USER\AppData\Local\Temp\claude\f9f63e8f631888cc\8db41cf3-2b22-4601-9bb0-37bb55848ac8\scratchpad\ab\`
(`shop-skill`, `shop-base`, `book-skill`, `book-base`, `score-*.json`)
