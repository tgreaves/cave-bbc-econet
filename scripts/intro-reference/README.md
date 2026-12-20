# Checking the loading sequence against the original

The web version's loading sequence (`static/js/intro.js`) was checked by running the original programs in [jsbeeb](https://github.com/mattgodbolt/jsbeeb) and comparing what they did with what the model does. See `original/cave-plus/analysed/docs/LOADING-SEQUENCE.md` for the results.

```bash
git clone https://github.com/mattgodbolt/jsbeeb && (cd jsbeeb && npm install --omit=dev)

python3 make_disc.py cave.ssd --stub-mc          # MC replaced by a marker, for N and T
JSBEEB=$PWD/jsbeeb node capture_jsbeeb.mjs cave.ssd original_n N
node run_model.cjs model_n N
python3 compare.py original_n model_n

python3 make_disc.py cave-mc.ssd                 # the real MC, Check and CAVE, for Y
JSBEEB=$PWD/jsbeeb node capture_jsbeeb.mjs cave-mc.ssd original_y Y
```

In the emulator the files come off a DFS disc, not an Econet file server, so loading times differ, and the run stops where CAVE first needs the network (`*NET`: "Bad command at line 30"). On the T path the emulator then repeats the rubble, because `*BYE` is an Econet command too.
