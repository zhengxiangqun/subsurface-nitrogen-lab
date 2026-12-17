# Planting dates and zero uptake

The example rotation starts its first crop on simulation day 60. With day 1 set to 2025-01-01, that is 2025-03-01. Initial plant N and standing-plant slot are zero, so days 1–59 represent a bare plot. Calendar events drive root/canopy development, demand and accessible supply. Uptake can start on the planting day when growing conditions permit; there is no fixed 60-day waiting period.

The irrigation scene now shows the applied planting periods, initial inventory, recorded zero intervals, first positive uptake/inventory dates and the last committed day's root, temperature, water, demand and supply values. Uncomputed days are not zeros. Historical observations use that day's recorded calculations. Edited expressions take precedence, and unexplained outcomes link to the actual function instead of asserting a preset cause.

Use **Edit planting dates / species** to open the graphical calendar. Dates, species and duration remain editable. Run the draft independently or apply it and recalculate. Draft edits alone do not modify the main case. Represent vegetation already present at the start with appropriate initial stocks, plant type and active-season dates. Dormant perennial inventory remains standing. This change does not silently turn the bare-plot example into year-round planting.

Bare plots no longer show plant symbols; scene biomass is labeled as standing dry matter. A harvest can leave zero inventory even when uptake has occurred, so inventory and uptake are reported separately. Plant curves use distinct variable identities.

Uptake draws from soil mineral N containing both initial soil N and transformed influent N. Source attribution is not tracked. Growth expressions, temperature responses and conservation thresholds are unchanged. This update is an interface explanation and isolated process-model regression, not new 2-D or field validation.
