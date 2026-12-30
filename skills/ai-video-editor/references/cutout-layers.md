# cutout-layers

Read pipeline.md in this folder for shared rules and job paths. Follow the requested scope.

**Handoff** stories.json with approved shots → overlays with behind or follow → storyboard

| Input | Status |
|---|---|
| Shots chosen and working as straight cuts | Required |
| Frames of the shot, viewed at its start, middle and end | Required |
| The person model, for behind only | Optional. Without it the program refuses. Ask the creator before any download |

## Behind a person

Write behind: true on a text, paint, card or circle overlay. The person is cut out of every frame and laid back on top. When heads are tilted, the clip lies on its side, or a face touches the edge, write behind: "careful". Every frame is then looked at five ways, which takes about five times as long. Always enlarge the faces in the finished pictures: a letter over a face is a fault, never depth.

1. **It needs a reason.** Depth suits one big word at the moment the film names its idea. Once in a short film is usually enough.
2. **Choose the shot.** One or two people, large in the frame, clear against the background, moving calmly. The cut-out finds every person it can see, so a crowd becomes one front layer. It is weak on people far away, thin hair, held objects and fast blur.
3. **Make the word survive.** Use a few heavy letters, wider than the person, with the first and last letters always visible. Place it behind shoulders or head. If the person covers a letter that changes the meaning, move the word or do without. A line people must read never goes behind.
4. **Refused:** a shot that touches a whip pan, zoom-through or hidden cut, a floating picture, a still, or a shot where no person is found.
5. **Look at the storyboard** at the start, middle and end of the overlay: hands, hair, the gap between arm and body, and anything held. Afterwards look at the joins sheet and a few full frames of the preview for shimmer along the edge.
6. **Fallback:** the same word beside the person, above or below.

## Following a person or thing

Write follow: {at, box, grow} on an overlay. at is seconds into the shot. box is [left, top, width, height] of the thing in the finished frame at that moment, as parts from 0 to 1. x and y are where the overlay sits at that moment. grow: true makes it grow and shrink with the thing.

- Mark something with detail and a clear outline: a face, a printed shirt, a sign, a bag. Plain cloth, sky and water give nothing to hold on to.
- Mark a moment when it is large, sharp and uncovered. Leave a little of the thing out of the box instead of taking in background.
- Use a short label beside it, not a sentence. Leave space so that it never lands on a face or leaves the frame.
- When the program says it lost sight, end the overlay sooner, mark another moment or do without. Do not guess a path by hand.

## Keeping something in view

Write keep: {at, box, closer, place, smooth} on a shot instead of move, closer or focus. Here box is measured in the whole clip picture, not in the finished frame. closer is 1 to 2.2. place is where the thing should sit, [across, down], normally [0.5, 0.45]. smooth is in seconds, normally 0.35. The view eases like a person turning a camera and stops at the clip's edge. Use it when a person walks through a wide shot. Skip it when the camera already follows them.

## Done when

The storyboard shows each overlay at its start, middle and end with no covered meaning, the reason is written, and any person who can be recognised is noted for permission.
