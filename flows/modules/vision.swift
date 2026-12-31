import Foundation
import Vision

let input = FileHandle.standardInput.readDataToEndOfFile()
let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
request.recognitionLanguages = ["zh-Hans", "en-US"]
request.usesLanguageCorrection = false
do {
    try VNImageRequestHandler(data: input, options: [:]).perform([request])
    let rows = (request.results ?? []).compactMap { observation -> [String: Any]? in
        guard let line = observation.topCandidates(1).first else { return nil }
        let box = observation.boundingBox
        return ["text": line.string, "confidence": line.confidence,
                "box": [box.minX, 1 - box.maxY, box.width, box.height]]
    }
    FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject: rows))
} catch {
    exit(1)
}
