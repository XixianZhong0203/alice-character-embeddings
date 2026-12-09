import Foundation
import NaturalLanguage

struct Mention: Codable {
    let block: Int
    let name: String
}

let input = FileHandle.standardInput.readDataToEndOfFile()
let blocks = try JSONDecoder().decode([String].self, from: input)
let tagger = NLTagger(tagSchemes: [.nameType])
var mentions: [Mention] = []
for (index, text) in blocks.enumerated() {
    tagger.string = text
    tagger.setLanguage(.english, range: text.startIndex..<text.endIndex)
    tagger.enumerateTags(in: text.startIndex..<text.endIndex, unit: .word,
                         scheme: .nameType, options: [.omitWhitespace, .omitPunctuation, .joinNames]) { tag, range in
        if tag == .personalName {
            mentions.append(Mention(block: index + 1, name: String(text[range])))
        }
        return true
    }
}
FileHandle.standardOutput.write(try JSONEncoder().encode(mentions))
