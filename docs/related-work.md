# Related work

The work nearest to this project, what each piece does, and where this project differs. The
searches behind it were made on 17 December 2026 and are listed at the end. Entries marked
"abstract only" were read only that far.

## Cracks in cathode images

**The dataset's authors** (Tegetmeyer-Kleine and others, 2026) segment three crack classes in three
whole sections. They test on separate image columns and against one expert, give ranges from
resampled blocks, report that their model finds 69% of the labelled hairline area, and state that
how many labels are needed was not tested. This project uses their images and labels. It does not
propose a better segmentation model.

**The National Renewable Energy Laboratory and Ulm University** published the closest line of work:

- Furat and others (npj Computational Materials, 2022) sharpen coarse microscope images of cracked
  NMC532 cathodes with a neural network. They train it on 33 real pairs of the same area at two
  pixel sizes, 2.5 times apart, and show that cracks are found better in the sharpened images than in
  coarse images merely enlarged. This is the nearest existing measurement of what pixel size costs.
  It compares networks at one ratio. It does not give the pixel size at which count, length or
  area stops being usable.
- Furat and others (Journal of The Electrochemical Society, 2022) measure cracks across charge rates and cycle
  numbers. Cracking tracks capacity loss over the first 25 cycles and not over the hundreds that
  follow. The point made here with the stored cell, that crack images cannot stand in for capacity,
  therefore has a precedent on more cells.
- Furat and others (Energy Storage Materials, 2024) compare cycling temperatures. They estimate each
  particle's surface per volume from the perimeter and area of its cross-section, and correct the
  porosity profile of particles for the fact that a flat cut rarely passes through the centre.
- Rieder and others (2024) build 3D models of cracked particles from 2D sections.

They compare distributions across conditions. No error range that includes segmentation error was
found on any crack measurement in the four.

**Müller and others** (2021) train on artificial electrode images. **Barisin and others** (2022) test
crack-finding methods for concrete on drawn cracks placed in real scans. Drawing cracks of known shape
into real images, as done here, follows the second.

## Error from images to numbers

- **ImageRep** (Dahari and others, 2025) estimates, from one image, the error in a phase fraction
  caused by imaging too small an area. It takes the segmentation as given, and its README says that
  segmentation error also contributes "and may be larger".
- **Norris and others** (2024) carry segmentation uncertainty from a Bayesian network through to
  transport properties of a graphite electrode imaged by X-ray. **Krygier and others** (2021) did this earlier
  for image-based simulation in general. Both describe the spread a network is unsure about. Neither
  corrects a bias against independent labels.
- **Li and others** (Measurement, 2025; abstract only) attach uncertainty to segmented
  alloy micrographs and the quantities measured from them.
- **Polaron** (2026) describes a score for how unfamiliar an image is to a segmentation model, and a
  comparison of predicted against expert crack fractions. Neither post gives an error range on the
  final number.

## Correcting a total with a few labels

- **Satellite mapping** has done this for decades. Olofsson and others (2014) set out the standard
  practice: draw check points with known odds, and correct the mapped area with them.
- **Prediction-powered inference** (Angelopoulos and others, Science, 2023) is the general form: use a model
  everywhere, labels on a random few, and correct the total by the average difference.
- **Lu and others** (arXiv 2407.13659) applied it to satellite maps. The area example is in the early
  versions (read: version 3, September 2024). The current version (7, July 2025) is retitled, keeps
  the method for regression only, and points area estimates back to the post-stratified estimator
  that mapping already used. This project therefore treats prediction-powered inference and the
  older survey estimators as one family, and claims neither.
- **RAFT** (Mika and others, Micron, 2026; abstract only) frames the area fraction of a micrograph as a
  sampling problem solved by labelling random points, without a model.

## Limits of the image itself

- **The National Institute of Standards and Technology** (Bajcsy and others, 2025) published simulated microscope
  images with graded noise and contrast, networks trained on them, and the point at which
  segmentation breaks down, compared with the Rose rule that a feature needs a signal about five
  times the noise. The images are simulated and not of battery material, and the published sets vary noise and
  contrast, not pixel size. Noise
  and contrast limits found here can be set beside theirs.
- No source was found that states how many pixels must span a crack before its count, length or area
  can be trusted.

## Why a cell can fail while its images look fine, and surface from crack length

Read on 20 December 2026 for [`failed-cell.md`](failed-cell.md), each in the passages that page names, none
about the stored cell. The page marks every expected result either with one of these or as the project's
reading, not checked against a source.

- Birkl (doctoral thesis, Oxford, 2017) sets out three signatures of degradation (lithium lost to side
  reactions such as film growth, and active material lost at each electrode, among them through lost
  electrical contact) and how a slow discharge curve and its differential show each.
- Cai and others (Advanced Materials, 2025) find in Ni-rich cells cycled to 4.6 V that a large capacity loss
  is mostly limited by slow transport and almost fully comes back under slow, "kinetic-free" conditions.
- Giles and others (2025) take apart two retired pouch cells: lost lithium through a thicker surface film, and
  in the overcharged one dry layers of the stack; the electrodes' capacity came back when lithium was put back.
- Morali and Erol (2020) fit impedance spectra of commercial cells with circuits that have separate parts for
  ohmic resistance, transfer through the surface film and charge transfer, and note that the semicircles overlap.
- Rieder and others (2024) say cracks can both raise the reactive surface and cut internal connectivity, and
  in their model of cracked particles raise a particle's specific surface by a factor of 1.5 (short cracks) to 2
  (long cracks). The page also uses the passage that cracking can expose active material to the electrolyte.
- For turning crack length in a section into surface: a stereology page (stereology.info) and a lecture
  report on integral geometry (Kiderlen, 2010), whose two results combine to S_V = (4/pi) L_A; Furat and others
  (2024) apply the same prefactor 4/pi to the perimeter per area of the solid. The textbooks they cite were not
  opened.

## Are there real paired images to test on?

Looked for: the same area imaged at a fine and a coarse pixel size, openly downloadable.

| Pairs | Material | Public? |
|---|---|---|
| Furat and others (2022): 33 pairs, 2.5 times apart | Cracked NMC532 cathode, the right material | **No.** "Available from the corresponding authors on reasonable request" |
| Qian and others (2020), Zenodo 5525321: 22 pairs at 10,000 and 20,000 times | Nanomaterials, not electrodes | Yes, CC BY 4.0, 42 MB |
| de Haan and others (2019): 40 pairs | Gold particles on carbon | No data statement found in the paper |
| Zenodo 8133431 | Mouse brain | Restricted |

No public pair of battery electrode images was found. The limits measured here are therefore
**simulated**, and say so. The Zenodo pairs could test the simulated blur and noise on another
material. They cannot confirm a crack limit, and have not been downloaded.

## What is claimed here

Not claimed: the segmentation, the correction method, crack stereology, or the observation that
cracks and capacity can part ways. All have precedents above.

Claimed, as far as the searches below show:

1. measured limits of pixel size, blur, noise and contrast for each crack type, separately for count,
   length and area;
2. one error budget that puts image area, segmentation, labelling and image quality side by side for a crack
   measurement;
3. a verdict tied to a stated tolerance that may be "cannot tell", with what to collect next.

Nothing found does any of the three for electrode images. Absence from a search is weaker
than proof of absence. The first item stands closest to existing work (Furat 2022 and the
NIST study), and the third is an application of equivalence testing, which is standard elsewhere.

## Searches

Web and arXiv searches on 17 December 2026, for: the two crack-paper titles and their data; paired
low- and high-resolution electron-microscope images; detection limits in simulated microscope
images; prediction-powered inference with microscopy and with segmentation; bias-corrected area
fractions from few labels; uncertainty budgets and inconclusive verdicts for microstructure
measurement; pixel size and crack measurement; disagreement between annotators on electrode images.

Further web searches on 20 December 2026, for: the stereological relation between crack length in a section
and surface per volume; degradation signatures and differential voltage analysis; gas evolution, electrolyte
dry-out, surface reconstruction of Ni-rich cathodes and impedance of commercial cells. Several publisher pages
refused the download and were not read; the ones listed above were.

## References

- Tegetmeyer-Kleine, Schmitt, Aquino, Rahe, Sauer and Li, "Label-efficient crack quantification in lithium-ion cathodes with pretrained encoders", arXiv 2608.27162v2, 2026. Data: doi 10.6084/m9.figshare.32975921.
- Furat, Finegan, Yang, Kirstein, Smith and Schmidt, "Super-resolving microscopy images of Li-ion electrodes for fine-feature quantification using generative adversarial networks", npj Computational Materials 8, 68, 2022. doi 10.1038/s41524-022-00749-z.
- Furat, Finegan, Yang, Tanim, Smith and Schmidt, "Quantifying the impact of charge rate and number of cycles on structural degeneration of Li-ion battery electrodes", Journal of The Electrochemical Society 169, 100541, 2022. doi 10.1149/1945-7111/ac99a1.
- Furat, Finegan, Yang, Neumann, Kim, Tanim, Weddle, Smith and Schmidt, "Quantifying the impact of operating temperature on cracking in battery electrodes, using super-resolution of microscopy images and stereology", Energy Storage Materials 64, 103036, 2024. doi 10.1016/j.ensm.2023.103036.
- Rieder, Furat, Usseglio-Viretta, Allen, Weddle, Finegan, Smith and Schmidt, "Stochastic 3D reconstruction of cracked polycrystalline NMC particles using 2D SEM data", arXiv 2410.12020, 2024.
- Müller and others, "Deep learning-based segmentation of lithium-ion battery microstructures enhanced by artificially generated electrodes", Nature Communications 12, 6205, 2021 (abstract only).
- Barisin, Jung, Müsebeck, Redenbach and Schladitz, "Methods for segmenting cracks in 3d images of concrete: a comparison based on semi-synthetic images", Pattern Recognition 129, 108747, 2022 (abstract only).
- Dahari, Docherty, Kench and Cooper, "Prediction of microstructural representativity from a single image", Advanced Science 12, e14149, 2025. doi 10.1002/advs.202414149.
- Dahari, Kench, Squires and Cooper, "Fusion of complementary 2D and 3D mesostructural datasets using generative adversarial networks", arXiv 2110.11281, 2022.
- Norris, Ayyaswamy, Vishnugopi, Martinez, Roberts and Mukherjee, "Uncertainty quantification and propagation in lithium-ion battery electrodes using Bayesian convolutional neural networks", Energy Storage Materials 67, 103251, 2024. doi 10.1016/j.ensm.2024.103251.
- Krygier and others, "Quantifying the unknown impact of segmentation uncertainty on image-based simulations", Nature Communications 12, 5414, 2021. arXiv 2012.09913 (abstract only).
- Li, Liu, Chen and Wang, "Uncertainty estimation method based on Dirichlet distribution for microstructure segmentation and measurement in aluminum alloy metallographic images", Measurement, 2025. doi 10.1016/j.measurement.2025.116744 (abstract only).
- Polaron, "Polaron automates quantification of cracks for more robust supplier qualification", 13 May 2026, and "Trust in microstructure quantification", 12 August 2026, polaron.ai/newsroom.
- Olofsson, Foody, Herold, Stehman, Woodcock and Wulder, "Good practices for estimating area and assessing accuracy of land change", Remote Sensing of Environment 148, 42–57, 2014. doi 10.1016/j.rse.2014.02.015 (abstract only).
- Angelopoulos, Bates, Fannjiang, Jordan and Zrnic, "Prediction-powered inference", Science 382, 669–674, 2023. doi 10.1126/science.adi6000 (abstract only).
- Lu, Kluger, Bates and Wang, "Regression coefficient estimation from remote sensing maps", arXiv 2407.13659v7, 2025; version 3 (2024) by Lu, Bates and Wang, "Quantifying uncertainty in area and regression coefficient estimation from remote sensing maps".
- Mika, McIntyre, Sevart, Hurley, Miller and Aitkaliyeva, "RAFT: a program for area fraction measurement of digital micrographs", Micron, 2026. doi 10.1016/j.micron.2025.103984 (abstract only).
- Bajcsy, Wiseman, Majurski and Vladar, "Detection limits of AI-based SEM dimensional metrology", SPIE Advanced Lithography + Patterning, 2025; data: doi 10.18434/mds2-3838 (dataset page only).
- Qian, Xu, Drummy and Ding, "Effective super-resolution methods for paired electron microscopic images", IEEE Transactions on Image Processing 29, 7317–7330, 2020. Data: Zenodo 5525321 (dataset page only).
- de Haan, Ballard, Rivenson, Wu and Ozcan, "Resolution enhancement in scanning electron microscopy using deep learning", Scientific Reports 9, 12050, 2019. doi 10.1038/s41598-019-48444-2 (abstract only).
- Birkl, "Diagnosis and Prognosis of Degradation in Lithium-Ion Batteries", doctoral thesis, University of Oxford, 2017. https://ora.ox.ac.uk/objects/uuid:7d8ccb9c-1469-4209-9995-5871fc908b54 (passages read).
- Cai, Zhou, Li, Yang, Huang and others, "Kinetically dormant Ni-rich layered cathode during high-voltage operation", Advanced Materials 37(14), 2419253, 2025. doi 10.1002/adma.202419253 (abstract, introduction and first results section read).
- Giles, Jarvis, Attidekou and others, "Probing the cause of capacity fade in large-format Li-ion pouch cells through multimodal characterization", Advanced Energy and Sustainability Research, 2025. doi 10.1002/aesr.202500243 (teardown, discussion and conclusions read).
- Morali and Erol, "Analysis of electrochemical impedance spectroscopy response for commercial lithium-ion batteries: modeling of equivalent circuit elements", Turkish Journal of Chemistry 44(3), 602-613, 2020. doi 10.3906/kim-1910-72 (abstract and discussion read).
- Kiderlen, "Introduction into integral geometry and stereology", Thiele Centre research report 03, Aarhus University, 2010 (the passage on the Steinhaus estimator read).
- "Surface - region", stereology.info. https://stereology.info/surface/ (read).
