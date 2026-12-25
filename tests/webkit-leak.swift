// For tests/webkit-leak.test.sh: loads one address with WebKit or with a background download, and ends after 5 seconds.
import WebKit

let url = URL(string: CommandLine.arguments[2])!
var keep: Any   // the loader lives until the end
if CommandLine.arguments[1] == "webkit" {
    let view = WKWebView()
    view.load(URLRequest(url: url))
    keep = view
} else {
    let session = URLSession(configuration: .background(withIdentifier: "lokal.test." + UUID().uuidString))
    session.downloadTask(with: url).resume()
    keep = session
}
RunLoop.main.run(until: Date(timeIntervalSinceNow: 5))
print("ran")
