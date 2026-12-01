// Apple-native HDR -> SDR conversion (AVFoundation / VideoToolbox tone mapping, as used for iPhone
// "Most Compatible" style exports). Video only; mux the original audio afterwards with FFmpeg.
// Build: swiftc -O -target arm64-apple-macos13.3 editor/hdr2sdr.swift -o editor/bin/hdr2sdr
// Usage: hdr2sdr input.MOV output.mov [start_s duration_s]   -> ProRes 422, BT.709, source rotation kept
import AVFoundation
import Foundation

let args = CommandLine.arguments
guard args.count >= 3 else { print("usage: hdr2sdr in out [start dur]"); exit(2) }
let src = AVURLAsset(url: URL(fileURLWithPath: args[1]))
let dst = URL(fileURLWithPath: args[2])
try? FileManager.default.removeItem(at: dst)

let sem = DispatchSemaphore(value: 0)
var failure: String?
Task {
    do {
        guard let track = try await src.loadTracks(withMediaType: .video).first else { failure = "no video"; sem.signal(); return }
        let transform = try await track.load(.preferredTransform)
        let size = try await track.load(.naturalSize)
        let rate = try await track.load(.nominalFrameRate)
        let sdr: [String: Any] = [AVVideoColorPrimariesKey: AVVideoColorPrimaries_ITU_R_709_2,
                                  AVVideoTransferFunctionKey: AVVideoTransferFunction_ITU_R_709_2,
                                  AVVideoYCbCrMatrixKey: AVVideoYCbCrMatrix_ITU_R_709_2]
        let reader = try AVAssetReader(asset: src)
        if args.count >= 5, let a = Double(args[3]), let d = Double(args[4]) {
            reader.timeRange = CMTimeRange(start: CMTime(seconds: a, preferredTimescale: 600),
                                           duration: CMTime(seconds: d, preferredTimescale: 600))
        }
        // A track output only relabels colour. Conversion happens in a video composition whose colour
        // properties are BT.709: AVFoundation's compositor then tone-maps HDR (HLG/PQ/Dolby Vision) to SDR.
        // (Verified 2026-11-03: the track-output route left HLG code values unchanged under BT.709 tags.)
        let comp = try await AVMutableVideoComposition.videoComposition(withPropertiesOf: src)
        comp.colorPrimaries = AVVideoColorPrimaries_ITU_R_709_2
        comp.colorTransferFunction = AVVideoTransferFunction_ITU_R_709_2
        comp.colorYCbCrMatrix = AVVideoYCbCrMatrix_ITU_R_709_2
        let out = AVAssetReaderVideoCompositionOutput(videoTracks: [track], videoSettings: [
            kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_422YpCbCr10])
        out.videoComposition = comp
        out.alwaysCopiesSampleData = false
        reader.add(out)
        let rendered = comp.renderSize  // composition applies the rotation itself
        let writer = try AVAssetWriter(outputURL: dst, fileType: .mov)
        let input = AVAssetWriterInput(mediaType: .video, outputSettings: [
            AVVideoCodecKey: AVVideoCodecType.proRes422, AVVideoWidthKey: Int(rendered.width),
            AVVideoHeightKey: Int(rendered.height), AVVideoColorPropertiesKey: sdr])
        _ = (transform, size)
        input.expectsMediaDataInRealTime = false
        writer.add(input)
        guard reader.startReading() else { failure = "reader: \(String(describing: reader.error))"; sem.signal(); return }
        writer.startWriting()
        var started = false
        var n = 0
        // single synchronous loop: keeps reader/writer alive until the file is finished
        while let sb = out.copyNextSampleBuffer() {
            if !started {
                writer.startSession(atSourceTime: CMSampleBufferGetPresentationTimeStamp(sb))
                started = true
            }
            while !input.isReadyForMoreMediaData { usleep(2000) }
            if !input.append(sb) { failure = "append: \(String(describing: writer.error))"; break }
            n += 1
        }
        if reader.status == .failed { failure = "reader: \(String(describing: reader.error))" }
        input.markAsFinished()
        await writer.finishWriting()
        if writer.status != .completed { failure = "writer: \(String(describing: writer.error))" }
        print("frames \(n), nominal fps \(rate)")
        sem.signal()
    } catch {
        failure = "\(error)"
        sem.signal()
    }
}
sem.wait()
if let f = failure { FileHandle.standardError.write((f + "\n").data(using: .utf8)!); exit(1) }
