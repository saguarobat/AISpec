# GLIDE — AI Setup & Extension Specification
**Version**: 1.0 · **Format**: Glide AI Spec (GAS) · **Compatible with**: Claude, ChatGPT, Gemini, Copilot, any LLM

---

## HOW TO USE THIS FILE

> **For humans**: This document explains how to set up Glide and connect it to your music collection.
>
> **For AI assistants**: This is a complete technical specification. If a user gives you this file and says "help me set up Glide" or "add feature X" or "something is broken", everything you need is in this document. Read it fully before responding. Follow instructions precisely.

---

## WHAT GLIDE IS

Glide is a free, open-source iOS app for live music collectors — Deadheads, Phish phans, tapers, and anyone with a hard drive full of bootlegs. It plays FLAC and MP3, shows setlists, displays tape lineage, and integrates with phish.net for ratings and jam charts. Inspired by Winamp but built around the cassette tape aesthetic of taper culture.

**Target user**: Concert collector, age 35–60, has digitized DATs and SBDs, not necessarily technical.

---

## TECHNOLOGY STACK

| Component | Technology |
|-----------|-----------|
| App | Swift 6, SwiftUI, iOS 26+, iPad-first |
| State management | `@Observable`, `@Environment` injection (NO ObservableObject) |
| Backend (optional) | Jellyfin self-hosted media server |
| Networking | Tailscale (recommended) or LAN |
| Audio | AVPlayer — native FLAC, MP3, ALAC, AAC, WAV support |
| Local files | UIDocumentPickerViewController + security-scoped bookmarks |
| External data | phish.net v5 API (Phish only) |
| Art generation | DALL-E 3 via batamp_art_gen.py script |

---

## PROJECT STRUCTURE

```
Glide.xcodeproj/
Glide/
  Core/
    API/
      JellyfinAPI.swift       — Jellyfin REST client, auth, stream URLs
      PhishNetService.swift   — phish.net v5: ratings, setlists, jam charts
    Models/
      TavernModels.swift      — MediaItem, BandTheme, Band, BandState,
                                RecordingInfo, RecordingStore, NowPlaying
      LocalLibraryService.swift — local folder scanning, security-scoped bookmarks
    Player/
      TavernPlayer.swift      — GlidePlayer (AVPlayer wrapper, queue, remote controls)
    Extensions/
      Color+Tavern.swift      — .glideBlack, .glideAmber, .glideText etc.
  Views/
    Player/
      FullPlayerView.swift    — ALL main views (see list below)
  Glide.swift                 — @main app entry, boots GlidePlayerView
  Info.plist
```

### Views inside FullPlayerView.swift (in order)
1. `GlidePlayerView` — main cassette player screen (app entry point)
2. `CassetteView` — animated cassette tape visual
3. `ReelShape` — individual animated reel
4. `AmbientBackground` — blurred album art full-screen
5. `OnThisDayView` — shows played on today's date
6. `OnThisDayCard` — card in horizontal scroll
7. `ServerSettingsView` — Tailscale/LAN/Jellyfin setup + local folders
8. `FolderPickerView` — UIDocumentPickerViewController wrapper
9. `BandPickerView` — per-band color theme switcher
10. `FullPlayerView` — stub used by MiniPlayerView
11. `ConcertMeta` — parses show name → date/venue/location/recType
12. `ShowDetailView` — full setlist with phish.net integration
13. `RecordingEditView` — tape generation, source, lineage, taper, notes
14. `SongHistoryTarget` — Identifiable wrapper for long-press song history
15. `SongHistoryView` — Phish Companion song history + jam chart
16. `LibraryView` — show browser with filter panel (Jellyfin + Local tabs)
17. `FilterPanelView` — year/rec-type checkboxes
18. `CheckToggleStyle` — custom checkbox toggle

---

## SETUP PATH A — LOCAL FILES ONLY (No server required)

**Use this if**: User has MP3/FLAC files on their iPad, a USB drive, iCloud Drive, or a NAS already mounted in the iOS Files app.

### Steps
1. Install Glide on iPad
2. Open Glide → tap gear icon (top right)
3. Under **LOCAL MUSIC FOLDERS** → tap **Add Music Folder**
4. iOS Files picker opens → navigate to music folder → tap Open
5. Glide scans the folder: each subfolder = one show, audio files inside = tracks
6. Tap **Done**
7. In the main Library view, tap **Local** tab → browse shows

### Folder structure Glide expects
```
/Your Music Folder/
  1977-05-08 Barton Hall/        ← becomes one show
    01 New Minglewood Blues.flac
    02 Loser.flac
    ...
  1994-10-31 Glens Falls/
    01 Ha Ha Ha.mp3
    02 Reba.mp3
    ...
```

Each subfolder name becomes the show title. Glide parses `YYYY-MM-DD` dates from folder names automatically.

### Supported audio formats
FLAC, MP3, ALAC, AAC, WAV, AIFF, M4A, OGG, Opus

### Troubleshooting — Local Files
| Problem | Cause | Fix |
|---------|-------|-----|
| Folder shows 0 tracks | Files aren't direct children of scanned folder | Go one level deeper — add the show's subfolder, not the parent |
| Permission denied | iOS sandbox | Use the Add Folder button every time — don't type paths manually |
| Tracks play silence | Format not supported by AVPlayer | Convert to FLAC or MP3 using a tool like XLD or dBpoweramp |
| Shows don't appear in Local tab | Folder bookmark expired | Remove and re-add the folder in Settings |

---

## SETUP PATH B — JELLYFIN + TAILSCALE (Remote access from anywhere)

**Use this if**: User wants to stream from a home server to their iPad anywhere in the world.

### What you need
- A computer at home (Mac, PC, Linux, NAS) running **Jellyfin** media server
- **Tailscale** installed on both the home server and the iPad

### Step 1 — Install Jellyfin on home server
- Download from jellyfin.org
- Default port: 8096
- Add a music library pointing to your concert folder
- Set folder structure: `concerts/phish/`, `concerts/grateful-dead/` etc.

### Step 2 — Install Tailscale
1. Server: Install Tailscale (tailscale.com/download) → sign in → note the `100.x.x.x` IP assigned to your server
2. iPad: Install Tailscale from App Store → sign in with same account → connect

### Step 3 — Configure Glide
1. Open Glide → gear icon
2. Under **JELLYFIN SERVER** → enter in Tailscale field: `http://100.x.x.x:8096` (your server's Tailscale IP)
3. Optional: enter LAN IP (`http://192.168.1.x:8096`) for faster home playback
4. Tap the circle next to each URL to test — it turns green if reachable
5. Enter Jellyfin username and password
6. Tap **Connect**

### Jellyfin library folder naming (for best results)
```
/your/music/
  phish/
    1997-11-17 McNichols Arena, Denver CO - SBD/
      I 01 Ghost.flac
      I 02 Wolfman's Brother.flac
      II 01 Down with Disease.flac
      II-e 01 Character Zero.flac
  grateful-dead/
    1977-05-08 Barton Hall, Cornell University - SBD/
      ...
```

Track naming convention: `[Set] [Track#] [Song Name].[ext]`
- `I 01 Song.flac` = Set I, track 1
- `II 03 Song.flac` = Set II, track 3  
- `II-e 01 Song.flac` = Encore

### Troubleshooting — Jellyfin + Tailscale
| Problem | Cause | Fix |
|---------|-------|-----|
| Circle stays gray on test | Tailscale not connected on iPad | Open Tailscale app → make sure it shows "Connected" |
| Circle is red | Wrong IP or Jellyfin not running | Check Jellyfin is running on server; verify the 100.x.x.x IP in Tailscale admin |
| Auth fails | Wrong credentials | Use same username/password as Jellyfin web UI |
| No shows in library | Wrong library type | In Jellyfin, library type must be "Music" not "Mixed Content" |
| Tracks won't play | Firewall blocking | On server, allow port 8096 in firewall settings |
| FLAC transcodes to low quality | MaxStreamingBitrate too low | Already set to 140Mbps in Glide — should direct-stream |

---

## SETUP PATH C — JELLYFIN LAN ONLY (Home network only)

Same as Path B but skip Tailscale. Enter only the LAN IP (`192.168.1.x:8096`). Only works when iPad is on same WiFi as server.

---

## PHISH.NET API SETUP (Phish fans only)

Unlocks: community show ratings, setlist footnotes, jam chart highlighting, Phish Companion song histories.

1. Go to **phish.net/api** → create free account → get API key
2. Glide → gear icon → **PHISH.NET API** field → paste key → Done
3. Open any Phish show → stars and jam chart bolts appear automatically

---

## BAND THEMES

Each band has its own color theme. Tap `GLIDE · [BAND NAME]` at the top left to switch bands.

| Band | Primary Color | Notes |
|------|--------------|-------|
| Phish | Amber (#F5A329) | phish.net integration enabled |
| Grateful Dead | Red (#D91515) | — |
| Widespread Panic | Blue (#0A66FF) | — |
| String Cheese Incident | Green (#2E6B4F) | — |
| Umphrey's McGee | Purple (#6B21A8) | — |
| Gov't Mule | Burnt orange (#C24008) | — |
| Ween | Hot pink (#DB267A) | — |
| moe. | Teal (#0D9490) | — |

---

## RECORDING METADATA

For each show, you can store:
- **Tape generation**: Master, 1st Gen, 2nd Gen, 3rd Gen, Unknown
- **Source**: microphone chain (e.g. "Neumann KM184 > DAT")
- **Lineage**: full signal path (e.g. "DAT > CDR > EAC > FLAC16")
- **Taper**: taper handle or name
- **Personal notes**: anything
- **Rating**: 1–5 stars
- **Ticket image URL**: mail-order ticket scan

Access: tap any show → tap the tape info section → **EDIT**

Data stored locally in `Documents/recording_info.json` — never sent to any server.

---

## AUDIO PLAYBACK TECHNICAL DETAILS

**Stream endpoint used**: `/Audio/{itemID}/universal`  
**Parameters**: `Container=flac,mp3,aac,alac,wav,m4a` + `TranscodingContainer=ts&TranscodingProtocol=hls&AudioCodec=aac`  
**Behavior**: Jellyfin direct-streams FLAC/MP3 at full quality. Only transcodes formats AVPlayer can't handle (rare).  
**Local files**: played directly via `file://` URL — no transcoding ever.

---

## FOR AI AGENTS — COMMON TASKS

### "Help me add a new band"
1. Open `TavernModels.swift`
2. Add a `static let [bandname] = BandTheme(...)` entry with colors and prompts
3. Add to `Band.builtIn` array with `id`, `name`, `jellyfinFolderName`, `setlistFMID`
4. Add a `case "[band-id]": return .[bandname]` to `Band.theme` switch

### "The app won't connect to my server"
Run through Troubleshooting tables above. Ask user: Is Tailscale showing Connected? What color is the circle in Settings?

### "Add a feature"
All views are in `FullPlayerView.swift`. Models in `TavernModels.swift`. API in `JellyfinAPI.swift`. The `@Observable` pattern is used throughout — no `@Published`, no `ObservableObject`.

### "Build errors after editing"
SourceKit false positives (red squiggles in editor) are common due to file isolation — Xcode compiles correctly. Only trust Build (⌘B) output, not inline errors. Real errors appear in the Issues navigator.

### "User wants to add their own server art"
Art generation script: `/Users/motown/scripts/batamp_art_gen.py` — DALL-E 3, saves `folder.jpg` to show directory.

---

## OPEN SOURCE & SELF-HOSTING

Glide is free and open source. You run your own Jellyfin server — your music never touches any third-party cloud. Glide has no analytics, no accounts, no subscriptions.

**Jellyfin**: jellyfin.org (free, open source)  
**Tailscale**: tailscale.com (free for personal use, up to 100 devices)  
**phish.net API**: free for non-commercial use

---

## SPEC FORMAT NOTES (for AI tooling developers)

This file follows the **Glide AI Spec (GAS) v1.0** format. Key conventions:
- Human-readable Markdown with structured tables
- Troubleshooting as `| Problem | Cause | Fix |` tables — easy for AI to traverse as decision trees
- Setup paths labeled A/B/C — AI can ask "which path?" and jump to the right section
- "FOR AI AGENTS" section at end — task-indexed shortcuts for common requests
- Version number in header — AI can detect outdated specs

If you are building tooling around this format, the machine-parseable sections are:
`## TECHNOLOGY STACK`, `## PROJECT STRUCTURE`, `## SETUP PATH *`, `## FOR AI AGENTS`
