# Truthline browser extension

Load this folder as an unpacked Chromium extension:

1. Open `chrome://extensions` (or `edge://extensions`).
2. Enable Developer mode.
3. Choose **Load unpacked** and select this `extension/` folder.
4. Click the Truthline toolbar button to open its side panel, then set the
   backend URL under the settings gear.

The extension uses the same WebSocket and `/link-text` API as the mobile app.
For live microphone checks, allow microphone access when prompted and keep the
side panel open until the check is finished.
Under **Audio source**, choose **Microphone** or **Browser tab (share audio)**.
For browser audio, click **Start listening**, then choose the tab in Chrome's
sharing picker and enable **Share tab audio**. Chrome requires sharing a tab
with video, but Truthline only uses its audio. Browser pages such as
`chrome://extensions` cannot be captured.
