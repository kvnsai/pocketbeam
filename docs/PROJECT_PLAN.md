For your selected requirements, I recommend building WiFi File Sharing as a lightweight, single-server, single-client application with browser-based clients.

We can keep the first version completely independent of cloud services. No database, no GitHub token service, no WebRTC, and no internet dependency.

The laptop or PC will host everything locally. Phones, tablets, and other computers will connect through their browsers.
1. Final architecture
V1 architecture
 Local Wi-Fi · One client · One server
Laptop / PC — Server

Python + FastAPI
Authoritative device

Authentication

Token generation, expiration, session management


File service

Upload, download, listing, deletion



HTTP over local Wi-Fi — port 8080

Client device

Android / iPhone / Tablet / PC browser
No installation required


Technology choices
Component	Technology
Backend	Python 3.11+
API framework	FastAPI
Frontend	HTML, CSS, JavaScript
API communication	HTTP REST
Authentication	Cryptographically random token
File handling	Streaming uploads/downloads
QR code	Later enhancement
Storage	Local filesystem
Deployment	Native Python initially
I deliberately recommend plain HTML, CSS, and JavaScript instead of React for the first version. The application is small enough that a frontend framework would introduce unnecessary complexity.

We can move to React later if the interface grows.
2. Detailed application workflow
There will be two operating states.
Server-side workflow
1. Start server
   
   User runs the application on the laptop. It discovers its LAN IP and starts listening on port 8080.
2. Generate pairing token
   
   Server generates an eight-character random token with a five-minute expiration.
3. Display connection details
   
   The dashboard displays the server IP, port, token, and a connection URL.
4. Wait for client
   
   Server accepts one pairing request and rejects additional clients while a session is active.
5. Transfer files
   
   Server receives uploads and makes available files downloadable.
6. Disconnect
   
   Server invalidates the session and allows another client to pair.
Client-side workflow
1. Client connects to the server URL.
2. Client enters the pairing token.
3. Server validates the token.
4. Server issues a session credential.
5. Client can upload or download files.
6. Client disconnects when finished.
Authentication design
I recommend two separate credentials rather than using the pairing token for every request.
Credential	Purpose	Lifetime
Pairing token	Initial authentication	5 minutes
Session token	Authenticated file operations	Until disconnect/server shutdown
The pairing token is single-use. After successful authentication, it cannot be reused.

This also prevents someone from using the original pairing token after a client has already connected.
3. API design
We'll keep the API simple and version it from the beginning.
Method	Endpoint	Purpose	Authentication
GET	/api/status	Server status	No
POST	/api/pair	Authenticate client	Pairing token
POST	/api/upload	Upload file	Session token
GET	/api/files	List files	Session token
GET	/api/download/{id}	Download file	Session token
DELETE	/api/files/{id}	Delete file	Session token
POST	/api/disconnect	End session	Session token
The server will maintain its authentication state in memory. A database isn't necessary for this first version.
4. Project directory structure
wifi-file-sharing/
│
├── server/
│   ├── main.py
│   ├── auth.py
│   ├── network.py
│   ├── transfer.py
│   └── config.py
│
├── frontend/
│   ├── index.html
│   ├── style.css
│   └── app.js
│
├── storage/
│   └── .gitkeep
│
├── requirements.txt
├── .gitignore
└── README.md


The frontend will be served directly by FastAPI. This is important: both the frontend and backend will share the same origin, avoiding unnecessary browser cross-origin and mixed-content complications.
5. Initial implementation
I've prepared a working V1 project scaffold with the following functionality:
Starter project created
wifi-file-sharing-v1.zip

Python backend + browser frontend · 12 files


Download the V1 project

Implemented
- [x] Local FastAPI server
- [x] LAN IP discovery
- [x] Secure random pairing token
- [x] Five-minute token expiration and renewal
- [x] Single-client authentication
- [x] Session-based authorization
- [x] File upload
- [x] File listing
- [x] File download
- [x] File deletion
- [x] Disconnect functionality
- [x] Responsive browser interface
- [x] Upload progress indicator

The Python source has passed a syntax check and the ZIP archive has been verified. This is an initial implementation, not yet a fully tested production release.
6. Run the application
On your laptop or PC:

Step 1 — Extract the project
unzip wifi-file-sharing-v1.zip
cd wifi-file-sharing


Step 2 — Create a Python environment
python3 -m venv .venv
source .venv/bin/activate


Step 3 — Install dependencies
pip install -r requirements.txt


Step 4 — Start the server
python -m server.main


You should see something similar to:
WiFi File Sharing server starting

Server dashboard:
http://127.0.0.1:8080

Client URL:
http://192.168.1.105:8080

Pairing token:
A7K9-P2MX

Keep this terminal open while sharing.


Step 5 — Connect your phone
- Open http://192.168.1.105:8080 on your phone.
- Enter the pairing token displayed on the laptop.
- Select a file and upload it.
- Download files shared by the server.
Open http://127.0.0.1:8080 on the laptop to access the server dashboard and pairing token.

Make sure TCP port 8080 is allowed through the laptop firewall on the private network.