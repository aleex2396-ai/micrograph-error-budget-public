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
