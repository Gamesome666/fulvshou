# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

福禄寿 (fulvshou) — A real-time health monitoring app for wearable devices (heart rate, body temperature, battery). Built with **uni-app (Vue 3)** compiling to H5, WeChat Mini Program, and native App. Backend is a **Node.js** server bridging MQTT hardware data to the frontend via WebSocket.

## Build & Run

**Backend (Node.js + Express):**
```bash
cd server
npm install       # first time only
npm start         # starts on port 3000, mock data enabled by default
```

**Frontend (uni-app):**
- Open in HBuilderX → Run → Run to Browser (H5)
- Or CLI: `npm run dev:h5` / `npm run dev:mp-weixin`
- No top-level `package.json` — relies on HBuilderX build pipeline

**Verify backend:**
```bash
curl http://localhost:3000/api/data
```

## Architecture

### Data Flow
```
Hardware → MQTT Broker → server/index.js (subscribe) → WebSocket /ws → store.js → pages (watch + ref)
```

### Key Files

| File | Role |
|------|------|
| `server/config.js` | MQTT broker URL, credentials, topic, mock toggle |
| `server/index.js` | Express API + MQTT client + WebSocket server + mock generator |
| `utils/store.js` | Global reactive store (Vue 3 `reactive` + `readonly`), WebSocket client with exponential backoff reconnection |
| `utils/config.js` | Frontend backend URLs (`BASE_URL`, `WS_URL`), `USE_MOCK` flag |
| `utils/tool.js` | Shared helpers: `getHeartRateClass()`, `getTempClass()`, `useStaticRes()` |
| `pages.json` | Route config + tab bar (4 tabs: index, data, detail, device) |
| `manifest.json` | uni-app platform config (appid empty, targets H5 + mini programs + App) |

### State Management

No Vuex/Pinia. Uses a lightweight custom store in `utils/store.js`:
- `state.deviceData` — latest sensor readings (heartRate, temperature, status, battery, online, timestamp)
- `state.history` — ring buffer, max 50 entries
- `state.devices` — device list with online status
- Pages consume via `const store = useStore()` then `watch(() => store.state.deviceData, ...)` with `{ deep: true }`

### Page Data Pattern

All pages follow the same pattern:
1. Import `useStore` from `@/utils/store.js`
2. Call `store.connectWebSocket()` in `onMounted`
3. `watch(() => store.state.deviceData, callback, { deep: true })` to sync into local `ref()` variables
4. Import `getHeartRateClass` / `getTempClass` from `@/utils/tool.js` for status coloring

### Mock Data Mode

Two independent mock layers exist:
- **Backend**: `server/config.js: useMockData: true` → generates random data every 3s, broadcasts via WebSocket
- **Frontend**: `utils/config.js: USE_MOCK: true` → `store.js` generates its own data, no backend needed

Set both to `false` when connecting real hardware.

### Switching to Real Hardware

1. `server/config.js`: set `useMockData: false`, fill in MQTT `brokerUrl`, `username`, `password`, `topic`
2. `utils/config.js`: set `USE_MOCK: false`, update `BASE_URL`/`WS_URL` if server is not localhost
3. MQTT spec: `docs/hardware-software-mqtt-spec.md`

## Styling Conventions

- All units in `rpx` (uni-app responsive pixel)
- Theme: `$theme-color: #30BAA1` (teal), `$theme-color-light: #D6F1EC`
- Health status colors: `.normal` (#30BAA1 green), `.high` (#ff4444 red), `.low` (#4488ff blue)
- Page horizontal margin: `margin: 0 30rpx`
- Card style: `border-radius: 20rpx`, white bg, light box-shadow
- SCSS mixins: `@import "@/common/style/base-mixin.scss"` for `@mixin center`
- SCSS variables: `@import "@/common/style/base-variable.scss"` for theme colors

## uni-app Specifics

- Conditional compilation: `// #ifdef VUE3` / `// #ifndef VUE3` in `main.js`, `/* #ifdef H5 */` / `/* #ifdef MP */` in styles
- Tab bar defined in `pages.json` with icons from `static/` directory
- 30+ uni-ui components in `uni_modules/` (actively used: `uni-search-bar`, `uni-segmented-control`, `uni-icons`)
- `uni.promisify.adaptor.js` converts callback APIs to Promise-based

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/data` | GET | Latest device data |
| `/api/data/history` | GET | History array (max 50) |
| `/api/device` | GET | Device info (name, battery, online) |
| `/api/devices` | GET | All devices list |
| `/api/user` | GET | User profile |
| `/api/data` | POST | Push test data |

WebSocket: `ws://localhost:3000/ws` — pushes `{ type: 'data', payload: {...} }` on every update.

## Git Workflow

- Remote: `https://github.com/Gamesome666/fulvshou.git` (branch: `main`)
- Commit message format: `type: 简短中文描述` (e.g. `feat: 添加心率异常报警`, `fix: 修复体温数据绑定`)
- **Before every commit**: if the changes affect project structure, API, config, or features, update `README.md` first, then commit code + README together. Do NOT commit code changes without updating docs when relevant.
- Push after each commit: `git push`

## Not Yet Implemented

- Login/authentication (login page is UI-only, no routing guard)
- User page data sync (reads store once in `onMounted`, does not watch for changes)
- Time range filtering on detail page (day/week/month buttons exist but have no effect)
- Real database (all data is in-memory, lost on restart)
