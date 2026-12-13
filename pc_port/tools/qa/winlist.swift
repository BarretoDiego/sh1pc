// Lista as janelas de um PID: JSON [{id,x,y,w,h,onscreen,layer,title}].
// Uso: winlist <pid>. Nunca captura nada; só descobre o CGWindowID da janela do jogo.
import Foundation
import CoreGraphics

guard CommandLine.arguments.count > 1, let want = Int32(CommandLine.arguments[1]) else {
    FileHandle.standardError.write("uso: winlist <pid>\n".data(using: .utf8)!)
    exit(2)
}
let opts: CGWindowListOption = [.optionAll, .excludeDesktopElements]
let info = (CGWindowListCopyWindowInfo(opts, kCGNullWindowID) as? [[String: Any]]) ?? []
var out: [[String: Any]] = []
for w in info {
    guard let pid = w[kCGWindowOwnerPID as String] as? Int32, pid == want else { continue }
    let b = (w[kCGWindowBounds as String] as? [String: Any]) ?? [:]
    out.append([
        "id": (w[kCGWindowNumber as String] as? Int) ?? 0,
        "x": (b["X"] as? Double) ?? 0, "y": (b["Y"] as? Double) ?? 0,
        "w": (b["Width"] as? Double) ?? 0, "h": (b["Height"] as? Double) ?? 0,
        "onscreen": (w[kCGWindowIsOnscreen as String] as? Bool) ?? false,
        "layer": (w[kCGWindowLayer as String] as? Int) ?? 0,
        "title": (w[kCGWindowName as String] as? String) ?? "",
    ])
}
let data = try JSONSerialization.data(withJSONObject: out)
print(String(data: data, encoding: .utf8)!)
