import SwiftUI

/// Wessen Gesicht nachgerechnet wird und welches im Bild gemeint ist (wie components/FaceChoice.tsx unter Windows). Sonst bekäme das
/// deutlichste Gesicht das Bild der ersten Person.
struct FaceChoiceView: View {
    var people: [FacePhoto.Person] = []
    var chosen: String?
    var pick: ((String) -> Void)?
    /// das Gesicht von links gezählt, 0 = ganz links
    let left: Int?
    let set: (Int?) -> Void

    static func place(_ i: Int) -> String { i == 0 ? t("ganz links", "far left") : t("das \(i + 1). von links", "number \(i + 1) from the left") }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            if !people.isEmpty, let pick {
                Text(t("Wessen Gesicht?", "Whose face?")).font(.caption).foregroundStyle(.secondary)
                FlowWrap(spacing: 6) {
                    ForEach(people) { p in
                        let on = chosen == p.assetID
                        Button { pick(p.assetID) } label: {
                            HStack(spacing: 6) {
                                StudioThumb(assetID: p.assetID, symbol: "person").frame(width: 30, height: 30).clipShape(RoundedRectangle(cornerRadius: 4))
                                Text(p.name.isEmpty ? t("ohne Namen", "no name") : p.name).lineLimit(1)
                            }
                            .padding(.leading, 4).padding(.trailing, 10).padding(.vertical, 4)
                            .overlay(RoundedRectangle(cornerRadius: 7).strokeBorder(on ? Color.green : Color.secondary.opacity(0.4), lineWidth: on ? 2 : 1))
                            .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                        .help(t("Gesicht aus dieser Charakterkarte nehmen", "Take the face from this character card"))
                        .accessibilityAddTraits(on ? .isSelected : [])
                    }
                }
            }
            HStack(spacing: 6) {
                Text(t("Welches Gesicht im Bild", "Which face in the picture")).font(.caption).foregroundStyle(.secondary)
                Picker("", selection: Binding(get: { left ?? -1 }, set: { set($0 < 0 ? nil : $0) })) {
                    Text(people.isEmpty ? t("das deutlichste (Vorgabe)", "the clearest one (default)") : t("bitte wählen", "please choose")).tag(-1)
                    ForEach(0..<6, id: \.self) { i in Text(Self.place(i)).tag(i) }
                }
                .labelsHidden().fixedSize()
            }
        }
    }
}

/// Die Person, die eine Bewegung übernimmt: aus einem Foto oder aus dem ersten Bild eines Videos
struct PersonPick: View {
    let home: String?
    let person: String?
    let pick: (String?) -> Void
    @State private var video: Bool?

    var body: some View {
        let have = person.flatMap { AssetSnapshot.shared.get($0) }.map(VideoTools.isVideo), clip = video ?? have ?? false
        VStack(alignment: .leading, spacing: 6) {
            FlowWrap(spacing: 6) {
                FlowToggle(label: t("Person aus einem Foto", "Person from a photo"), on: !clip) { video = false }
                FlowToggle(label: t("aus einem Video (erstes Bild)", "from a video (first frame)"), on: clip) { video = true }
            }
            ReferencePick(label: t("Person (Foto oder Video)", "Person (photo or video)"), video: clip, home: home, asset: have == clip ? person : nil, pick: pick)
        }
    }
}
