# SmartPick employee frontend

Start the Employees service as described in ../services/employees/README.md. Open this folder in a separate terminal:

```powershell
npm install
npm run dev
```

Visit http://127.0.0.1:5173. Sign in with your employee account. Start Picking opens the order queue. Open an incognito window or separate browser for a second employee. Orders assigned to another employee show their username and are locked; only the earliest available PENDING order is clickable. An active picker can view their order's product lines and manually mark it READY. Queue refreshes every two seconds. Backend claim endpoints enforce priority even if someone manually changes the frontend.

No Dijkstra routing, scan confirmation or real-time WebSocket is implemented yet.
