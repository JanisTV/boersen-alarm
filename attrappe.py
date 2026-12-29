# Nimmt Pushs an wie ntfy, leitet aber nichts weiter
import http.server, json
class A(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        n = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        print("ATTRAPPE", n["priority"], n["title"][:120], "|", n["message"].split("\n")[0][:110], flush=True)
        self.send_response(200); self.end_headers(); self.wfile.write(b"{}")
    def log_message(self, *a): pass
http.server.HTTPServer(("127.0.0.1", 8099), A).serve_forever()
