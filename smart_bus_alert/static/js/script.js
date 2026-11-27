document.addEventListener("DOMContentLoaded", function () {
  const role = document.getElementById("accountRole");
  const studentFields = document.getElementById("studentFields");
  const facultyFields = document.getElementById("facultyFields");
  const driverFields = document.getElementById("driverFields");
  function updateRoleFields() {
    if (!role) return;
    const isStudent = role.value === "student";
    const isFaculty = role.value === "faculty";
    const isDriver = role.value === "driver";
    studentFields.hidden = !isStudent;
    facultyFields.hidden = !isFaculty;
    driverFields.hidden = !isDriver;
    studentFields.querySelectorAll("input,select").forEach(el => {
      el.disabled = !isStudent;
      el.required = isStudent && ["register_number","department"].includes(el.name);
    });
    const facultyInput = facultyFields.querySelector("input");
    facultyInput.name = "department_faculty";
    facultyInput.disabled = !isFaculty;
    facultyInput.required = isFaculty;
    const driverSelect = driverFields.querySelector("select");
    driverSelect.disabled = !isDriver;
    driverSelect.required = isDriver;
  }
  if (role) { role.addEventListener("change", updateRoleFields); updateRoleFields(); }

  const title = document.getElementById("alertTitle");
  const type = document.getElementById("alertType");
  const route = document.getElementById("alertRoute");
  const description = document.getElementById("alertDescription");
  const alternativeRoute = document.getElementById("alternativeRoute");
  const preview = document.getElementById("messagePreview");
  function updatePreview() {
    if (!preview) return;
    const routeText = route && route.value ? route.selectedOptions[0].text : "All routes";
    const busText = route && route.value ? route.selectedOptions[0].text.split(" – ")[0] : "All buses";
    const alternativeText = alternativeRoute && alternativeRoute.value ? alternativeRoute.selectedOptions[0].text : "Not specified";
    const date = document.querySelector('input[name="affected_date"]');
    preview.textContent = `GOJAN COLLEGE – BUS ALERT\n\n${title.value || "Announcement title"}\nStatus / Type: ${type.value}\nBus Number: ${busText}\nRoute: ${routeText}\nDate: ${date ? (date.value || "Not specified") : "Not specified"}\nAlternative Bus: ${alternativeText}\n\nReason / Details: ${description.value || "Announcement details"}\n\nRegards,\nGOJAN College Transportation Department`;
  }
  [title,type,route,description,alternativeRoute,document.querySelector('input[name="affected_date"]')].forEach(el => { if (el) el.addEventListener("input", updatePreview); });
  updatePreview();
});
