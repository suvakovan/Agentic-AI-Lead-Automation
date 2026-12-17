# Google Calendar & Google Meet Setup (Phase 8)

Live Google Calendar integration is **optional** and **disabled by default** (`CALENDAR_MODE=simulation`).

## 1. Required Configuration

Install the optional client in the project environment before opting into live booking.

~~~powershell
.\.venv\Scripts\python.exe -m pip install google-api-python-client google-auth
~~~

The local assessment used the simulated provider. A live booking remains pending until the provider returns a successful video-conference link. Verify actual event and link creation with a dedicated test calendar before claiming a live Google Meet run.

1. Create OAuth 2.0 Desktop/Web credentials in Google Cloud Console with scopes:
   - `https://www.googleapis.com/auth/calendar.events`
   - `https://www.googleapis.com/auth/calendar.readonly`
2. Store `credentials.json` and `token.json` outside tracked Git paths (e.g., `secrets/`).
3. Set in `.env`:
   - `CALENDAR_MODE=google`
   - `GOOGLE_CALENDAR_ID=primary`
   - `GOOGLE_CREDENTIALS_PATH=secrets/credentials.json`
   - `GOOGLE_TOKEN_PATH=secrets/token.json`
4. Restart the FastAPI server and verify `GET /api/v1/integrations/calendar/status`.

## 2. Conference Creation

`GoogleCalendarProvider` uses `conferenceDataVersion=1` and `conferenceData.createRequest` (`hangoutsMeet`) with a unique `requestId` per booking. A meeting URL is stored only when Google returns `statusCode == "success"` with a video `entryPoint`.
