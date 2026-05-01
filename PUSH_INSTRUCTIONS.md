# Push to GitHub — Step by Step (for non-tech users)

Mục tiêu: đưa thư mục này lên GitHub thành repo public `vngminhnq7/xauusd-trading-workstation` để Xiaomi MiMo reviewer xem được.

---

## Bước 0 — Kiểm tra Anh đã đăng nhập GitHub trên macOS chưa

Mở Terminal (Cmd+Space → gõ "Terminal" → Enter), paste:

```bash
gh auth status
```

- **Nếu hiện** `✓ Logged in to github.com as vngminhnq7` → ✅ OK, sang Bước 1.
- **Nếu báo lỗi** "command not found: gh" → cài GitHub CLI:
  ```bash
  brew install gh
  ```
- **Nếu báo** "You are not logged in" → đăng nhập:
  ```bash
  gh auth login
  ```
  Chọn: **GitHub.com → HTTPS → Login with a web browser** → copy mã code → paste vào browser → đăng nhập bằng `vngminhnq7@gmail.com`.

---

## Bước 1 — Quét secret lần cuối (BẮT BUỘC)

Trước khi commit, chạy:

```bash
cd ~/xauusd-trading-workstation
ls -la .env 2>/dev/null
```

- **Nếu KHÔNG hiện gì** → tốt, .env không tồn tại → safe.
- **Nếu hiện file `.env`** → file đã có trong .gitignore nên git sẽ KHÔNG commit nó. Vẫn an toàn.

Chạy thêm:
```bash
grep -rEn "[0-9]{8,12}:[A-Za-z0-9_-]{30,}" --exclude-dir=.git --exclude-dir=node_modules .
```
**Phải KHÔNG ra kết quả nào.** Nếu ra → STOP, báo Claude assistant.

---

## Bước 2 — Khởi tạo git repo

```bash
cd ~/xauusd-trading-workstation
git init
git add .
git status
```

`git status` sẽ list các file SẼ được commit. Anh check qua:
- ✅ Phải có: README.md, LICENSE, .gitignore, mcp-servers/, analyzer/, bot/, docs/
- ❌ Không được có: `.env`, `bot.log`, `pending_signals.json`

Nếu thấy file nào lộ thì:
```bash
git rm --cached <tên-file>
```
rồi sửa `.gitignore`.

---

## Bước 3 — Tạo commit đầu tiên

```bash
git commit -m "Initial commit — XAUUSD Trading Workstation for Xiaomi MiMo submission"
```

---

## Bước 4 — Tạo repo trên GitHub và push

```bash
gh repo create vngminhnq7/xauusd-trading-workstation --public --source=. --remote=origin --push
```

GitHub CLI sẽ:
1. Tạo repo `xauusd-trading-workstation` trên `vngminhnq7` (public)
2. Push toàn bộ code lên
3. Set remote `origin`

Output cuối: `https://github.com/vngminhnq7/xauusd-trading-workstation` ← đây là URL submit cho Xiaomi.

---

## Bước 5 — Set repo description và topics

```bash
gh repo edit vngminhnq7/xauusd-trading-workstation \
  --description "Claude Code-orchestrated XAUUSD trading workstation. Custom MCP servers (MT5 + market-data) + Telegram bot. Submitted as proof for Xiaomi MiMo." \
  --add-topic claude-code \
  --add-topic mcp \
  --add-topic trading \
  --add-topic xauusd \
  --add-topic mt5 \
  --add-topic tradingview \
  --add-topic ai-agents
```

---

## Bước 6 — Verify trên web

Mở browser:
```bash
open https://github.com/vngminhnq7/xauusd-trading-workstation
```

Kiểm tra:
- ✅ README hiện ngay với architecture diagram (Mermaid render được)
- ✅ Topic tags hiện ở phần About bên phải
- ✅ License hiện "MIT"
- ✅ Click vào `analyzer/analyzer.py` → thấy code, có comment `[REDACTED]` ở SYSTEM_PROMPT
- ❌ KHÔNG thấy `.env`, `bot.log`, hay token nào

Anh search thử trong repo (phải không có match):
```
https://github.com/vngminhnq7/xauusd-trading-workstation/search?q=TELEGRAM_BOT_TOKEN
```

---

## Nếu cần update sau này

```bash
cd ~/xauusd-trading-workstation
# … sửa file …
git add .
git commit -m "mô tả thay đổi"
git push
```

---

## ⚠️ Nếu lỡ push nhầm secret

1. **Revoke token NGAY** (Telegram: `@BotFather → /revoke`).
2. Báo Claude assistant để hướng dẫn xóa khỏi git history.
3. Tạo token mới, update vào `.env` local (không commit).
