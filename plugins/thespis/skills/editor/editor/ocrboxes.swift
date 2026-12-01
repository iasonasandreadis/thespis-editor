// Apple Vision OCR: print pixel boxes (top-left origin) for each recognised line, and for a phrase if given.
// Build: swiftc -O -target arm64-apple-macos13.3 editor/ocrboxes.swift -o editor/bin/ocrboxes
// Usage: ocrboxes image.png ["phrase to locate"]   -> JSON lines {"text", "box":[x,y,w,h]} / {"phrase", "boxes":[...]}
import Foundation
import Vision
import AppKit

let args = CommandLine.arguments
guard args.count >= 2, let img = NSImage(contentsOfFile: args[1]),
      let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else { print("usage: ocrboxes img [phrase]"); exit(2) }
let W = CGFloat(cg.width), H = CGFloat(cg.height)
let req = VNRecognizeTextRequest()
req.recognitionLevel = .accurate
req.usesLanguageCorrection = false
try VNImageRequestHandler(cgImage: cg).perform([req])
func px(_ r: CGRect) -> [Int] { [Int(r.minX * W), Int((1 - r.maxY) * H), Int(r.width * W), Int(r.height * H)] }
let obs = (req.results ?? []).sorted { $0.boundingBox.maxY > $1.boundingBox.maxY }
let phrase = args.count >= 3 ? args[2].lowercased() : nil
var phraseBoxes: [[Int]] = []
for o in obs {
    guard let c = o.topCandidates(1).first else { continue }
    print(String(data: try JSONSerialization.data(withJSONObject: ["text": c.string, "box": px(o.boundingBox)]), encoding: .utf8)!)
    if let p = phrase {
        // phrase may span lines: match the longest prefix/suffix overlap of this line with the phrase
        let s = c.string.lowercased()
        let words = p.split(separator: " ").map(String.init)
        for n in stride(from: words.count, through: 1, by: -1) {
            var done = false
            for st in 0...(words.count - n) {
                let sub = words[st..<st + n].joined(separator: " ")
                if n < 2 && words.count > 1 && !(st == 0 || st + n == words.count) { continue }
                if let r = s.range(of: sub) {
                    let lo = s.distance(from: s.startIndex, to: r.lowerBound), hi = s.distance(from: s.startIndex, to: r.upperBound)
                    let orig = c.string
                    let rr = orig.index(orig.startIndex, offsetBy: lo)..<orig.index(orig.startIndex, offsetBy: hi)
                    if let b = try? c.boundingBox(for: rr)?.boundingBox { phraseBoxes.append(px(b)) }
                    done = true; break
                }
            }
            if done { break }
        }
    }
}
if let p = phrase { print(String(data: try JSONSerialization.data(withJSONObject: ["phrase": p, "boxes": phraseBoxes]), encoding: .utf8)!) }
