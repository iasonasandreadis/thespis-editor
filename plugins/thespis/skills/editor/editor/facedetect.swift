// Face/eye boxes for sampled frames via Apple Vision (on-device).
// Build: swiftc -O -target arm64-apple-macos13.3 editor/facedetect.swift -o editor/bin/facedetect
// Usage: facedetect frame1.png frame2.png ...  -> one JSON object per line.
// Coordinates are pixels with a top-left origin.
import Foundation
import Vision
import ImageIO

func pointsTopLeft(_ region: VNFaceLandmarkRegion2D?, _ box: CGRect, _ w: CGFloat, _ h: CGFloat) -> [CGPoint] {
    guard let region = region else { return [] }
    return region.normalizedPoints.map { p in
        CGPoint(x: (box.minX + p.x * box.width) * w, y: (1 - (box.minY + p.y * box.height)) * h)
    }
}

for path in CommandLine.arguments.dropFirst() {
    var out: [String: Any] = ["file": path, "faces": []]
    guard let src = CGImageSourceCreateWithURL(URL(fileURLWithPath: path) as CFURL, nil),
          let img = CGImageSourceCreateImageAtIndex(src, 0, nil) else {
        out["error"] = "unreadable"
        print(String(data: try! JSONSerialization.data(withJSONObject: out), encoding: .utf8)!)
        continue
    }
    let w = CGFloat(img.width), h = CGFloat(img.height)
    out["w"] = img.width; out["h"] = img.height
    let req = VNDetectFaceLandmarksRequest()
    do { try VNImageRequestHandler(cgImage: img, options: [:]).perform([req]) } catch { out["error"] = "\(error)" }
    var faces: [[String: Any]] = []
    for f in req.results ?? [] {
        let b = f.boundingBox
        var face: [String: Any] = ["box": [b.minX * w, (1 - b.maxY) * h, b.width * w, b.height * h],
                                   "confidence": f.confidence]
        let eyes = pointsTopLeft(f.landmarks?.leftEye, b, w, h) + pointsTopLeft(f.landmarks?.rightEye, b, w, h)
        if !eyes.isEmpty {
            face["eye_top"] = eyes.map { $0.y }.min()!
            face["eye_bottom"] = eyes.map { $0.y }.max()!
        }
        faces.append(face)
    }
    out["faces"] = faces
    print(String(data: try! JSONSerialization.data(withJSONObject: out), encoding: .utf8)!)
}
