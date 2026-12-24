# Polyester testnet — GitHub Actions

Klaim faucet harian 07:05 WIB + sesi trading quoting 6x sehari
(50 menit per sesi, tiap 4 jam) untuk 5 pair:
AVAX/ARB/POL/BONK/BCH-USDT. Repo publik = menit Actions gratis.

## Setup

1. Buat repo GitHub **publik** baru, upload isi folder ini
   (termasuk folder `.github`).
2. Repo → Settings → Secrets and variables → Actions → New repository
   secret, isi lima:
   - `CLAIM_API_KEY_ID`, `CLAIM_API_KEY_PRIVATE` (key Main Account)
   - `BOT_API_KEY_ID`, `BOT_API_KEY_PRIVATE` (key subaccount poets)
   - `POLYESTER_SUBACCOUNT_ID` (ID subaccount poets)
3. Tab Actions → aktifkan workflow bila diminta.
4. Uji manual: Actions → polyester-testnet → Run workflow → job
   `claim`, lalu sekali lagi job `trade`, cek log-nya.

Cron GitHub bisa terlambat beberapa menit saat ramai; klaim tetap
masuk hari UTC yang sama. Bot membatalkan order-nya sendiri di akhir
sesi dan berhenti total bila equity turun >10% dalam satu sesi.
Testnet, dana paper. Key hanya di Secrets, jangan pernah di file.
