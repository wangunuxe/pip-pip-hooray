#!/usr/bin/env bash
# Cold open: three generated stills with slow push-in, narration and one big caption each -> coldopen.mp4
set -euo pipefail
cd "$(dirname "$0")"
FONT=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf
shots=(shot1_pip shot2_standup shot3_fleet)
caps=("Developers pick new tools" "What should we act on this week?" "...or is it machines?")
rm -f list.txt
for i in 0 1 2; do
  a=c$((i+1)).mp3
  d=$(python3 -c "import subprocess;print(round(float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0','$a']))+0.8,2))")
  n=$(python3 -c "print(int($d*30))")
  printf '%s' "${caps[$i]}" > cap$i.txt
  ffmpeg -y -loglevel error -loop 1 -i ${shots[$i]}.png -i $a -filter_complex \
    "[0:v]scale=3840:-2,zoompan=z='1+0.08*on/$n':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=$n:s=1920x1080:fps=30,\
drawtext=expansion=none:fontfile=$FONT:textfile=cap$i.txt:fontsize=64:fontcolor=white:box=1:boxcolor=black@0.75:boxborderw=26:x=(w-text_w)/2:y=h-text_h-80,\
fade=t=in:st=0:d=0.3,fade=t=out:st=$(python3 -c "print($d-0.3)"):d=0.3[v];[1:a]adelay=200|200,apad[a]" \
    -map "[v]" -map "[a]" -t $d -c:v libx264 -preset veryfast -crf 18 -pix_fmt yuv420p -r 30 -c:a aac -b:a 160k -ar 48000 -ac 2 part$i.mp4
  echo "file '$PWD/part$i.mp4'" >> list.txt
done
ffmpeg -y -loglevel error -f concat -safe 0 -i list.txt -c copy -movflags +faststart coldopen.mp4
ffprobe -v error -show_entries format=duration -of csv=p=0 coldopen.mp4
