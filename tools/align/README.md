# Training the word aligner

`ltk/align.py` finds the words in speech with a small network. There are two, and these scripts made them: `ltk/assets/align.npz` for Phonon,
and `align_wide.npz` for every other voice (`docs/INTERNALS.md`, "Word times"). A new voice doesn't need a new network: test it first with
`ltk voices use`.

They are working scripts, kept as they were used except for their paths, and haven't been run since those were changed. They need
PyTorch, which LTK itself doesn't use. `PHONON` names a folder with `model/` (the files of `gradium/phonon-13.3m-en`) and
`voices/` (those of `gradium/phonon-voices`). Both networks learned from speech of the 13M model, whose licence, CC BY-NC 4.0,
allows no commercial use of the model; whether that reaches the networks isn't settled here.

1. `corpus.py` collects sentences from LTK's narration cache into `sents.json`.
2. `gen.py 0 5000` speaks them and about 1,700 sentences from Python docstrings in 30 voices, and keeps the sound's spectrum and the attention in
   `train/`. (`rep.py` and `mimi.py` copy Phonon's own network in NumPy to read its attention.)
3. `train.py EPOCHS out.pt` trains with CTC. For the first 70% of the epochs each letter must stay near where the model's attention was; after that it is free.
4. For `align_wide.npz`: `gen_wide.py` speaks 2,600 sentences with Phonon 31M in 24 voices, into `tr31/`, with the first network's times as the guide. Then
   `train_wide.py 24 wide.pt` trains on both folders, without the voices Zoey, Hugh, Hadley, Edwin, Juniper and Teddy, and bends the sound in many ways.
5. Save the weights as arrays in the `.npz`, then measure against word starts you read off spectrograms yourself, and on voices that weren't trained on.
