// Hands in sampled frames via Apple Vision (on-device): where the creator points (2026-12-01, video 035).
// Build: swiftc -O -target arm64-apple-macos13.3 editor/handpose.swift -o editor/bin/handpose
// Usage: handpose frame1.png frame2.png ...  -> one JSON object per line.
// Each hand: the index fingertip ("tip"), its middle joint ("pip"), the middle fingertip ("mtip"), the thumb tip
// ("ttip") and the wrist, as [x, y, confidence] in pixels with a top-left origin (points under 0.3 left out).
import Foundation
import Vision
import ImageIO

for path in CommandLine.arguments.dropFirst() {
    var out: [String: Any] = ["file": path, "hands": []]
    guard let src = CGImageSourceCreateWithURL(URL(fileURLWithPath: path) as CFURL, nil),
          let img = CGImageSourceCreateImageAtIndex(src, 0, nil) else {
        out["error"] = "unreadable"
        print(String(data: try! JSONSerialization.data(withJSONObject: out), encoding: .utf8)!)
        continue
    }
    let w = CGFloat(img.width), h = CGFloat(img.height)
    out["w"] = img.width; out["h"] = img.height
    let req = VNDetectHumanHandPoseRequest()
    req.maximumHandCount = 2
    do { try VNImageRequestHandler(cgImage: img, options: [:]).perform([req]) } catch { out["error"] = "\(error)" }
    var hands: [[String: Any]] = []
    for obs in req.results ?? [] {
        guard let pts = try? obs.recognizedPoints(.all) else { continue }
        var d: [String: Any] = ["conf": obs.confidence]
        let joints: [(String, VNHumanHandPoseObservation.JointName)] =
            [("tip", .indexTip), ("pip", .indexPIP), ("mcp", .indexMCP), ("mtip", .middleTip), ("ttip", .thumbTip),
             ("wrist", .wrist)]
        for (name, key) in joints {
            if let p = pts[key], p.confidence > 0.3 {
                d[name] = [Double(p.location.x * w), Double((1 - p.location.y) * h), Double(p.confidence)]
            }
        }
        hands.append(d)
    }
    out["hands"] = hands
    print(String(data: try! JSONSerialization.data(withJSONObject: out), encoding: .utf8)!)
}
