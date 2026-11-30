# qa-lens

**Skill สำหรับ Claude Code ที่ทำ QA หน้าเว็บแบบ Senior QA แล้วส่งงานให้ Dev ได้ทันที**

สั่งแค่ `/qa-lens` แล้ว Claude จะวางแผนการทดสอบจาก spec, ตรวจทุกหน้าอัตโนมัติ, ลองใช้งานจริงด้วยมือ, พิสูจน์ทุก bug ที่เจอ แล้วส่งงานให้ 3 อย่าง:

| ได้อะไร | หน้าตา |
|---|---|
| 📄 **รายงาน** `qa-lens.md` | ตาราง bug พร้อมรหัส (F1, U2, A3…), ความรุนแรง, ความมั่นใจ, เหตุผลที่ตัดสินว่าเป็น bug, วิธีทำให้เกิดซ้ำ, ตำแหน่งในโค้ด และตาราง **Coverage** ที่บอกว่าทดสอบอะไรไปแล้วและอะไรยังไม่ได้ทดสอบ |
| 🖼️ **ภาพตีกรอบ** `images/F1.png` | ภาพหน้าจอจริงที่มีกรอบแดงและกล่องข้อความบอกจุดที่ต้องแก้ ชื่อไฟล์ตรงกับรหัส bug |
| 📊 **สไลด์** `qa-lens-YYYY-MM-DD.pptx` | สไลด์สรุป → Coverage → สไลด์ละ 1 bug มีขั้นตอนทำซ้ำอยู่ใน speaker notes ส่งต่อ Dev ได้เลย |

> skill นี้ **รายงานอย่างเดียว ไม่แก้โค้ด** ของเว็บที่ทดสอบ

![ตัวอย่างภาพตีกรอบ](examples/demo-output/images/U1.png)

---

## ติดตั้ง (ครั้งเดียว)

ต้องมี Python 3.10+, git และ Microsoft Edge หรือ Chrome (ใช้ browser ที่มีอยู่แล้ว ไม่ต้องดาวน์โหลดเพิ่ม) skill เป็นรูปแบบ `SKILL.md` มาตรฐาน ใช้ได้ทั้ง Claude Code และ Codex เลือกตามเครื่องมือที่ใช้:

### Claude Code

**Windows (PowerShell):**

```powershell
irm https://raw.githubusercontent.com/wittawin-cop/qa-lens/main/install.ps1 | iex
```

**macOS / Linux:**

```bash
curl -fsSL https://raw.githubusercontent.com/wittawin-cop/qa-lens/main/install.sh | bash
```

ติดตั้งที่ `~/.claude/skills/qa-lens` จากนั้น**เปิด session ใหม่ของ Claude Code** แล้วพิมพ์ `/qa-lens`

### Codex (OpenAI Codex CLI / แอป Codex)

Codex อ่าน skill จาก `~/.codex/skills/` ([เอกสาร Codex Skills](https://developers.openai.com/codex/skills)) ใช้ตัวติดตั้งเดิม แค่ระบุโฟลเดอร์ปลายทาง:

**Windows (PowerShell):**

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/wittawin-cop/qa-lens/main/install.ps1))) -Dir "$HOME\.codex\skills\qa-lens"
```

**macOS / Linux:**

```bash
curl -fsSL https://raw.githubusercontent.com/wittawin-cop/qa-lens/main/install.sh | bash -s -- --dir ~/.codex/skills/qa-lens
```

Codex ตรวจเจอ skill ใหม่เองโดยอัตโนมัติ ถ้าไม่ขึ้นให้ restart Codex จากนั้นสั่งด้วยภาษาธรรมดา เช่น "ใช้ qa-lens ทดสอบ http://localhost:5173 แล้วทำสไลด์ส่ง dev" (หรือเรียกชื่อ skill ตามที่ Codex แสดงในรายการ skill)

> ถ้าอยากติดตั้งเฉพาะโปรเจกต์เดียว ให้ clone ลงโฟลเดอร์ skill ของ repo นั้นแทน (Claude: `.claude/skills/qa-lens`, Codex: `.agents/skills/qa-lens` ตามเอกสาร Codex) เอกสาร Codex ฉบับต่างๆ ระบุ path ระดับ repo ไม่ตรงกัน ตรวจเอกสารของเวอร์ชันที่ใช้อีกครั้ง

### ใช้ทั้งสองอย่าง

รันทั้งสองคำสั่งได้ แยกโฟลเดอร์กัน ไม่ชนกัน

## อัปเดตเป็นเวอร์ชันล่าสุด

**Claude Code:** พิมพ์

```
/qa-lens-update
```

Claude จะบอกว่าอัปเดตจากเวอร์ชันไหนเป็นเวอร์ชันไหน และมีอะไรใหม่ จากนั้นเปิด session ใหม่

**Codex (และทุกกรณี):** รันคำสั่งติดตั้งของ Codex ด้านบนซ้ำ ได้ผลเหมือนอัปเดต หรือพิมพ์ว่า "อัปเดต skill qa-lens" แล้วให้ Codex รัน `install.ps1` / `install.sh` ในโฟลเดอร์ skill

---

## วิธีใช้

| อยากทำอะไร | พิมพ์ |
|---|---|
| ทดสอบเว็บที่รันอยู่ | `/qa-lens http://localhost:5173` |
| ทดสอบโดยอิง spec | `/qa-lens ทดสอบตาม docs/spec.md` |
| ทดสอบซ้ำว่า bug แก้แล้วหรือยัง | `/qa-lens retest` |
| อัปเดตสไลด์เดิมที่ทีมใช้อยู่ | `/qa-lens อัปเดต deck <ไฟล์ .pptx หรือลิงก์ SharePoint>` |

หรือพิมพ์เป็นภาษาธรรมดาก็ได้ เช่น "ช่วย QA หน้านี้ให้หน่อย แล้วทำสไลด์ส่ง dev"

### Claude ทำอะไรบ้างระหว่างทดสอบ

1. **วางแผน**: อ่าน spec, README และ routes แล้วแบ่งเป็นพื้นที่ทดสอบ 8–20 เรื่องตาม SFDIPOT (โครงสร้าง, ฟังก์ชัน, ข้อมูล, การเชื่อมต่อ, แพลตฟอร์ม, การใช้งาน, เวลา) ให้คะแนนความเสี่ยงแต่ละเรื่อง แล้วเริ่มจากเรื่องที่เสี่ยงสูงก่อน
2. **ตรวจอัตโนมัติ** (`probe.py`): ทุกหน้า × ทุกขนาดจอ ใช้เวลาไม่กี่วินาที
   - ♿ Accessibility ตาม WCAG 2.2 AA (axe-core) และขนาดปุ่มบนมือถือ
   - ⚡ Performance ตาม Core Web Vitals (LCP, CLS) และขนาด JS
   - 🧱 console error, request ที่ fail, ลิงก์เสีย, ภาพเสีย, scroll แนวนอน
   - 🔒 security headers, cookie flags และ key ลับที่หลุดไปใน JavaScript (ดูอย่างเดียว)
3. **ลองใช้งานด้วยมือ**: flow หลัก, ค่าขอบ (0, ค่าสูงสุด, ติดลบ), refresh กลางทาง, กดซ้ำ, มือถือ, การสลับภาษา
4. **พิสูจน์ก่อนรายงาน**: ทำให้เกิดซ้ำ 2 ครั้ง, ตรวจว่าไม่ใช่สิ่งที่ตั้งใจออกแบบไว้, อ้างหลักฐาน แล้วให้คะแนนความมั่นใจ 1–10 ข้อที่มั่นใจต่ำกว่า 5 จะไปอยู่ในภาคผนวก ไม่ส่งให้ Dev
5. **ส่งงาน**: รายงาน, ภาพตีกรอบ, สไลด์ และสรุปว่าทดสอบไปกี่เรื่องจากที่วางแผนไว้ อะไรยังไม่ได้ทดสอบเพราะอะไร

### อ่านรายงานยังไง

- **Severity (ความรุนแรง):** 🔴 Critical ระบบพัง ข้อมูลหาย หรือ flow หลักใช้ไม่ได้ · 🟠 High ฟีเจอร์ทำงานผิด ไม่มีทางเลี่ยง · 🟡 Medium ใช้งานสับสนแต่มีทางเลี่ยง · 🔵 Low ความสวยงาม · ⚪ Suggestion ข้อเสนอแนะ
- **รหัส bug:** `F` ฟังก์ชัน · `U` หน้าตา · `A` Accessibility · `P` Performance · `S` Security · `C` เนื้อหา · `I` ข้อเสนอแนะ รหัสไม่ถูกนำกลับมาใช้ซ้ำ Dev อ้างอิงได้ตลอด
- **Confidence (ความมั่นใจ):** 9–10 = ทำซ้ำได้และเจอต้นเหตุในโค้ดแล้ว · 7–8 = ทำซ้ำได้ · 5–6 = น่าจะใช่ ควรตรวจซ้ำ
- **"Why it is a bug":** เหตุผลที่ตัดสินว่าผิด เช่น "spec.md ข้อ 3.1", "WCAG 1.4.3 contrast 4.5:1" ไม่มีการรายงานจากความรู้สึก

### สไลด์ที่อยู่บน SharePoint / PowerPoint Online

ให้กด **Sync** (หรือ **Add shortcut to My files**) ที่โฟลเดอร์นั้นใน OneDrive แล้วส่งลิงก์หรือ path ให้ Claude ระบบจะอัปเดตไฟล์ในเครื่อง แล้ว OneDrive จะ sync ขึ้นไปเอง ลิงก์เดิมใช้ต่อได้ สิ่งที่ทีมแก้ไว้ในสไลด์ (กล่องข้อความ, comment, notes) จะอยู่ครบ ส่วน bug ที่แก้แล้วจะได้ป้าย **FIXED** ระหว่างอัปเดตให้ปิดไฟล์ใน PowerPoint Online ไว้ก่อน

---

## ความปลอดภัย

- ทดสอบได้เฉพาะ `localhost`, `*.test` หรือ host ที่คุณใส่ไว้ใน `qa-lens.config.json` เท่านั้น ถ้าถูก redirect ออกไปที่อื่นจะหยุดทันที
- ปุ่มที่เปลี่ยนข้อมูล (submit, จอง, จ่ายเงิน, ลบ, ส่ง) **ต้องถามคุณก่อนทุกครั้ง**
- การล็อกอิน **คุณเป็นคนพิมพ์รหัสผ่านเอง** ในหน้าต่าง browser ที่เปิดขึ้นมา ระบบเก็บแค่ session (ไม่ขึ้น git) ไม่เก็บรหัสผ่าน
- การตรวจ security เป็นแบบดูอย่างเดียว ไม่โจมตีระบบ ไม่ยิงโหลด และไม่แตะข้อมูลของคนอื่น
- ภาพที่ตีกรอบไม่ผ่านเกณฑ์ (ข้อความเป็นแนวตั้ง, ล้นจอ, ทับกัน) จะถูกปฏิเสธและไม่เขียนทับภาพเดิม

## ตั้งค่า (ไม่ใส่ก็ได้)

สร้าง `qa-lens.config.json` ไว้ที่ root ของโปรเจกต์ (ดูตัวอย่างใน [config.example.json](config.example.json)) เพื่อกำหนด host ที่อนุญาต (เช่น staging), ขนาดจอ, ภาษาของรายงาน และฟอนต์ในสไลด์

ผลลัพธ์อยู่ที่ `<โปรเจกต์>/qa-lens/` หรือในโฟลเดอร์ที่ชื่อลงท้ายด้วย `workspace` ถ้ามี

---

## สำหรับผู้ดูแล skill

### วัดผลว่า skill เก่งขึ้นจริงไหม (evals)

`evals/finds-seeded-bugs/` คือร้านค้าจำลองที่**ฝัง bug ไว้ 17 ตัว**ครบทุกหมวด ส่วนเฉลยอยู่ใน `answer-key.json` แยกไว้ ไม่ให้ skill เห็น

```bash
# 1) เปิดร้านจำลอง
python evals/tools/serve_fixture.py --dir evals/finds-seeded-bugs/files/buggy-shop --port 8765
# 2) ให้ Claude ทดสอบ (ใช้ prompt ใน evals/finds-seeded-bugs/prompt.md) แล้วคิดคะแนน
python evals/score.py <โปรเจกต์>/qa-lens/qa-lens.json evals/finds-seeded-bugs/answer-key.json
```

score.py บอก **recall** (เจอ bug ที่ฝังไว้กี่ตัว), **precision** (รายงานถูกกี่ %) และรายการที่พลาด ผลของเวอร์ชัน 1.3.0: probe อย่างเดียวได้ recall 0.53 / precision 0.85 ส่วนการรัน skill ตั้งแต่ต้นจนจบโดย agent ที่ไม่เห็นเฉลย ได้ **recall 0.88 (15 จาก 17) / precision 1.0** ที่พลาดคือปุ่มตะกร้าและช่องค้นหา ซึ่งมีชื่อจาก "0" และ placeholder จึงเป็น bug ที่แทบไม่มีเครื่องมืออัตโนมัติจับได้ ใช้กับ `claude plugin eval` ได้ด้วย

### ปล่อยเวอร์ชันใหม่

1. แก้ skill → เพิ่มเลขใน `VERSION` → เขียนรายการใน `CHANGELOG.md`
2. รัน evals เทียบกับเวอร์ชันก่อน
3. commit และ push ขึ้น `main` แล้ว user จะได้เวอร์ชันใหม่เมื่อพิมพ์ `/qa-lens-update`

### โครงสร้าง

| Path | ทำอะไร |
|---|---|
| `SKILL.md` | ขั้นตอนหลักที่ Claude ทำตาม (สั้น ชี้ไปที่ references) |
| `references/` | รายละเอียดแต่ละขั้น ได้แก่ วางแผน, oracle และความมั่นใจ, probe, a11y, performance, security, ภาพ, สไลด์ |
| `scripts/qa_lens.py` | `init` `plan` `cover` `add` `update` `render` `check` |
| `scripts/probe.py` | ตรวจอัตโนมัติทุกหน้า × ทุกขนาดจอ |
| `scripts/capture.py` | เล่นขั้นตอนซ้ำ, ตีกรอบ, บันทึกภาพ (`--login`, `--image`) |
| `scripts/annotate.js` | ตัววาดกรอบและกล่องข้อความ |
| `scripts/build_pptx.py` | สร้างหรืออัปเดตสไลด์ (`--update`) |
| `scripts/vendor/` | axe-core 4.10.2 (MPL-2.0) |
| `install.ps1` `install.sh` `extras/` | ติดตั้ง, อัปเดต และคำสั่ง `/qa-lens-update` |
| `evals/` | ร้านค้าจำลองที่ฝัง bug, เฉลย และตัวคิดคะแนน |
| `templates/` `examples/` | template รายงาน และตัวอย่างผลลัพธ์ |
