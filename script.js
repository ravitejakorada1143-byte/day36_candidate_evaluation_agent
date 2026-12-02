
const form = document.getElementById("resumeForm");
const results = document.getElementById("results");
const loading = document.getElementById("loading");
const fileInput = document.getElementById("resume");
const fileName = document.getElementById("fileName");
const evaluateBtn = document.getElementById("evaluateBtn");


// ==================================================
// 1. DISPLAY SELECTED RESUME
// ==================================================

fileInput.addEventListener("change", () => {
    const file = fileInput.files[0];

    fileName.textContent = file
        ? file.name
        : "No file selected";
});


// ==================================================
// 2. SUBMIT RESUME FOR EVALUATION
// ==================================================

form.addEventListener("submit", async (event) => {

    event.preventDefault();

    const file = fileInput.files[0];

    if (!file) {
        showError("Please select a PDF or DOCX resume.");
        return;
    }

    const allowedExtensions = [".pdf", ".docx"];

    const extension = file.name
        .toLowerCase()
        .slice(file.name.lastIndexOf("."));

    if (!allowedExtensions.includes(extension)) {
        showError("Only PDF and DOCX files are supported.");
        return;
    }

    const formData = new FormData();
    formData.append("resume", file);

    results.replaceChildren();

    loading.style.display = "block";
    evaluateBtn.disabled = true;
    evaluateBtn.textContent = "Evaluating...";

    try {

        const response = await fetch("/evaluate", {
            method: "POST",
            body: formData
        });

        const data = await response.json();

        if (!response.ok || !data.success) {
            throw new Error(
                data.error || "Resume evaluation failed."
            );
        }

        displayResults(data);

    } catch (error) {

        showError(
            error.message || "Something went wrong. Please try again."
        );

    } finally {

        loading.style.display = "none";
        evaluateBtn.disabled = false;
        evaluateBtn.textContent = "Evaluate Candidate";
    }
});


// ==================================================
// 3. SAFE HTML ELEMENT CREATION
// ==================================================

function createElement(tag, className = "", text = "") {

    const element = document.createElement(tag);

    if (className) {
        element.className = className;
    }

    if (text !== undefined && text !== null) {
        element.textContent = String(text);
    }

    return element;
}


// ==================================================
// 4. MAIN RESULTS DISPLAY
// ==================================================

function displayResults(data) {

    results.replaceChildren();

    const profile = data.candidate_profile || {};

    const recommendedJobs = Array.isArray(data.recommended_jobs)
        ? data.recommended_jobs
        : [];

    const liveJobs = Array.isArray(data.live_jobs)
        ? data.live_jobs
        : [];

    // Show AI recommendations first.
    // If there are none, show the original live search results.
    const jobsToDisplay = recommendedJobs.length
        ? recommendedJobs
        : liveJobs;


    // ==================================================
    // RESULTS HEADER
    // ==================================================

    const heading = createElement(
        "div",
        "results-header"
    );

    heading.appendChild(
        createElement(
            "span",
            "phase-label",
            "EVALUATION RESULTS"
        )
    );

    heading.appendChild(
        createElement(
            "h2",
            "",
            "Candidate Analysis Report"
        )
    );

    heading.appendChild(
        createElement(
            "p",
            "",
            "AI-powered candidate evaluation and job matching results."
        )
    );

    results.appendChild(heading);


    // ==================================================
    // SUMMARY STATISTICS
    // ==================================================

    const stats = createElement(
        "div",
        "stats-grid"
    );

    stats.appendChild(
        createStat(
            "Jobs Found",
            data.total_jobs_found ?? liveJobs.length
        )
    );

    stats.appendChild(
        createStat(
            "Recommendations",
            data.total_recommendations ?? recommendedJobs.length
        )
    );

    stats.appendChild(
        createStat(
            "Experience",
            formatExperience(profile.total_experience_months)
        )
    );

    results.appendChild(stats);


    // ==================================================
    // CANDIDATE PROFILE
    // ==================================================

    const profileCard = createElement(
        "div",
        "result-card"
    );

    profileCard.appendChild(
        createElement(
            "h3",
            "",
            "Candidate Profile"
        )
    );

    profileCard.appendChild(
        createElement(
            "p",
            "candidate-name",
            profile.candidate_name || "Candidate"
        )
    );

    profileCard.appendChild(
        createElement(
            "p",
            "",
            profile.profile_summary || "No profile summary available."
        )
    );

    profileCard.appendChild(
        createElement(
            "p",
            "profile-detail",
            `Experience Level: ${profile.experience_level || "Not specified"}`
        )
    );

    profileCard.appendChild(
        createElement(
            "p",
            "profile-detail",
            `Total Experience: ${formatExperience(profile.total_experience_months)}`
        )
    );


    // Education

    profileCard.appendChild(
        createElement(
            "h4",
            "section-title",
            "Education"
        )
    );

    profileCard.appendChild(
        createElement(
            "p",
            "",
            formatList(profile.education)
        )
    );


    // Skills

    profileCard.appendChild(
        createElement(
            "h4",
            "section-title",
            "Candidate Skills"
        )
    );

    const skills = createElement(
        "div",
        "skills-container"
    );

    if (Array.isArray(profile.skills) && profile.skills.length) {

        profile.skills.forEach(skill => {

            skills.appendChild(
                createElement(
                    "span",
                    "skill-tag",
                    skill
                )
            );
        });

    } else {

        skills.appendChild(
            createElement(
                "span",
                "",
                "No skills found."
            )
        );
    }

    profileCard.appendChild(skills);


    // Work Experience

    profileCard.appendChild(
        createElement(
            "h4",
            "section-title",
            "Work Experience"
        )
    );

    if (
        Array.isArray(profile.experience) &&
        profile.experience.length
    ) {

        profile.experience.forEach(item => {

            const entry = createElement(
                "div",
                "experience-item"
            );

            entry.appendChild(
                createElement(
                    "strong",
                    "",
                    `${item.role || "Role"} - ${item.company || "Company"}`
                )
            );

            entry.appendChild(
                createElement(
                    "p",
                    "",
                    `${item.start_date || "Unknown"} to ${item.end_date || "Unknown"}`
                )
            );

            entry.appendChild(
                createElement(
                    "p",
                    "",
                    item.evidence || "No additional details."
                )
            );

            profileCard.appendChild(entry);
        });

    } else {

        profileCard.appendChild(
            createElement(
                "p",
                "",
                "No work experience details found."
            )
        );
    }


    // Projects

    if (profile.projects) {

        profileCard.appendChild(
            createElement(
                "h4",
                "section-title",
                "Projects"
            )
        );

        profileCard.appendChild(
            createElement(
                "p",
                "",
                formatList(profile.projects)
            )
        );
    }

    results.appendChild(profileCard);


    // ==================================================
    // JOB OPPORTUNITIES HEADER
    // ==================================================

    const jobsHeading = createElement(
        "div",
        "results-header"
    );

    jobsHeading.appendChild(
        createElement(
            "span",
            "phase-label",
            "JOB MATCHING"
        )
    );

    jobsHeading.appendChild(
        createElement(
            "h2",
            "",
            "Job Opportunities"
        )
    );

    jobsHeading.appendChild(
        createElement(
            "p",
            "",
            "Live job opportunities from LinkedIn and Naukri."
        )
    );

    results.appendChild(jobsHeading);


    // ==================================================
    // NO JOBS FOUND
    // ==================================================

    if (!jobsToDisplay.length) {

        results.appendChild(
            createElement(
                "div",
                "empty-state",
                "No LinkedIn or Naukri jobs were returned by the search. Please try again later."
            )
        );

        return;
    }


    // ==================================================
    // DISPLAY JOB CARDS
    // ==================================================

    jobsToDisplay.forEach((job, index) => {

        const card = createElement(
            "div",
            "job-card"
        );

        const top = createElement(
            "div",
            "job-card-top"
        );

        const jobInfo = createElement(
            "div",
            "job-info"
        );

        const source = job.source || getJobSource(
            job.source_url || job.url
        );

        jobInfo.appendChild(
            createElement(
                "span",
                "phase-label",
                source
            )
        );

        jobInfo.appendChild(
            createElement(
                "h3",
                "",
                job.job_title || job.title || "Job Title Not Available"
            )
        );

        jobInfo.appendChild(
            createElement(
                "p",
                "",
                job.company || "Company details not available"
            )
        );

        top.appendChild(jobInfo);


        // Match score is shown only for AI recommendations.

        if (recommendedJobs.length && job.match_score !== undefined) {

            top.appendChild(
                createElement(
                    "div",
                    "match-score",
                    `${job.match_score}%`
                )
            );
        }

        card.appendChild(top);


        // Job details

        const details = createElement(
            "div",
            "job-details"
        );

        details.appendChild(
            createElement(
                "p",
                "",
                `Source: ${source}`
            )
        );

        details.appendChild(
            createElement(
                "p",
                "",
                `Location: ${job.location || "Not specified"}`
            )
        );

        if (job.experience_required) {

            details.appendChild(
                createElement(
                    "p",
                    "",
                    `Experience Required: ${job.experience_required}`
                )
            );
        }

        if (job.description) {

            details.appendChild(
                createElement(
                    "p",
                    "",
                    job.description
                )
            );
        }

        card.appendChild(details);


        // AI matching information

        if (recommendedJobs.length) {

            card.appendChild(
                createElement(
                    "h4",
                    "section-title",
                    "Matched Skills"
                )
            );

            card.appendChild(
                createElement(
                    "p",
                    "",
                    formatList(job.matched_skills)
                )
            );

            card.appendChild(
                createElement(
                    "h4",
                    "section-title",
                    "Missing Skills"
                )
            );

            card.appendChild(
                createElement(
                    "p",
                    "",
                    formatList(job.missing_skills)
                )
            );

            card.appendChild(
                createElement(
                    "h4",
                    "section-title",
                    "Match Explanation"
                )
            );

            card.appendChild(
                createElement(
                    "p",
                    "",
                    job.match_explanation || "No explanation available."
                )
            );

        } else {

            card.appendChild(
                createElement(
                    "p",
                    "profile-detail",
                    "This job was found in the live search. AI matching has not produced a recommendation for it."
                )
            );
        }


        // ==================================================
        // ORIGINAL JOB APPLICATION LINK
        // ==================================================

        const jobUrl = job.source_url || job.url;

        if (jobUrl) {

            try {

                const url = new URL(jobUrl);

                const allowedDomain =
                    url.hostname === "linkedin.com" ||
                    url.hostname.endsWith(".linkedin.com") ||
                    url.hostname === "naukri.com" ||
                    url.hostname.endsWith(".naukri.com");

                if (
                    (url.protocol === "https:" || url.protocol === "http:") &&
                    allowedDomain
                ) {

                    const link = createElement(
                        "a",
                        "apply-link",
                        "View Job / Apply →"
                    );

                    link.href = url.href;
                    link.target = "_blank";
                    link.rel = "noopener noreferrer";

                    card.appendChild(link);

                } else {

                    card.appendChild(
                        createElement(
                            "p",
                            "",
                            "The job URL is not from an approved source."
                        )
                    );
                }

            } catch {

                card.appendChild(
                    createElement(
                        "p",
                        "",
                        "Job link is unavailable."
                    )
                );
            }

        } else {

            card.appendChild(
                createElement(
                    "p",
                    "",
                    "No job URL was provided by the search result."
                )
            );
        }

        results.appendChild(card);
    });


    // Show information when AI returned no recommendations.

    if (!recommendedJobs.length && liveJobs.length) {

        const note = createElement(
            "div",
            "empty-state",
            "Live job links are displayed above. AI matching did not recommend any jobs in this evaluation."
        );

        results.appendChild(note);
    }
}


// ==================================================
// 5. CREATE DASHBOARD STATISTIC
// ==================================================

function createStat(label, value) {

    const card = createElement(
        "div",
        "stat-card"
    );

    card.appendChild(
        createElement(
            "span",
            "",
            label
        )
    );

    card.appendChild(
        createElement(
            "strong",
            "",
            value
        )
    );

    return card;
}


// ==================================================
// 6. FORMAT EXPERIENCE
// ==================================================

function formatExperience(months) {

    const value = Number(months);

    if (!Number.isFinite(value) || value < 0) {
        return "Not specified";
    }

    const years = Math.floor(value / 12);
    const remainingMonths = value % 12;

    return `${years}y ${remainingMonths}m`;
}


// ==================================================
// 7. FORMAT ARRAYS AND OBJECTS
// ==================================================

function formatList(items) {

    if (Array.isArray(items)) {

        if (!items.length) {
            return "Not specified";
        }

        return items.map(item => {

            if (typeof item === "object" && item !== null) {

                return Object.values(item)
                    .filter(Boolean)
                    .join(" - ");
            }

            return String(item);

        }).join(", ");
    }

    if (items && typeof items === "object") {

        return Object.values(items)
            .filter(Boolean)
            .join(", ");
    }

    return items || "Not specified";
}


// ==================================================
// 8. IDENTIFY JOB SOURCE
// ==================================================

function getJobSource(jobUrl) {

    if (!jobUrl) {
        return "Job Source";
    }

    try {

        const hostname = new URL(jobUrl).hostname.toLowerCase();

        if (
            hostname === "linkedin.com" ||
            hostname.endsWith(".linkedin.com")
        ) {
            return "LinkedIn";
        }

        if (
            hostname === "naukri.com" ||
            hostname.endsWith(".naukri.com")
        ) {
            return "Naukri";
        }

    } catch (error) {

        return "Job Source";
    }

    return "Job Source";
}


// ==================================================
// 9. DISPLAY ERRORS
// ==================================================

function showError(message) {

    results.replaceChildren(
        createElement(
            "p",
            "error",
            message
        )
    );
}
