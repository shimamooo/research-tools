# Demo video

The video in the main README, written as a [Remotion](https://www.remotion.dev) project.
Everything in it is drawn in React; there are no screen recordings.

```bash
cd demo
npm install
npm run studio     # preview and scrub in the browser
npm run render     # writes ../assets/demo.mp4 (1920×1080, 30 fps)
```

The README's GIF is cut from that MP4 (title, SSH drops, Taildrop shelf):

```bash
cd ../assets
ffmpeg -i demo.mp4 -filter_complex "[0:v]trim=1.4:5.0,setpts=PTS-STARTPTS[a];\
[0:v]trim=19.75:29.4,setpts=PTS-STARTPTS[b];[0:v]trim=48.2:54.2,setpts=PTS-STARTPTS[c];\
[a][b][c]concat=n=3:v=1:a=0,fps=12,scale=960:-1:flags=lanczos,split[s0][s1];\
[s0]palettegen=max_colors=128:stats_mode=diff[p];\
[s1][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle" demo.gif
```

Scenes live in `src/scenes/`, shared pieces (windows, cursor, plots) in `src/ui.tsx`, and
the scene order and lengths in `src/Demo.tsx`.

Remotion has its own license: free for individuals and small teams, see
[remotion.dev/license](https://www.remotion.dev/license).
