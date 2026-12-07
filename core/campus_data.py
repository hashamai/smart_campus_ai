"""Shared facts used by preprocessing, rules, scheduling and navigation."""

REQUEST_TYPES = ["Navigation_Only", "Eligibility_Check", "Booking_or_Scheduling",
                 "Urgent_Service_Request", "Full_Service_Request"]
ROLES = ["Student", "Instructor", "Staff"]
SERVICES = ["Library", "AI Lab", "Instructor Resource", "Restricted Room",
            "Course Enrollment", "Medical", "Student Services", "Seminar"]
BOOKABLE_SERVICES = ["AI Lab", "Restricted Room", "Medical", "Seminar"]
TIME_SLOTS = ["09:00-10:00", "10:00-11:00", "11:00-12:00", "14:00-15:00"]
LOCATIONS = ["Main Gate", "Bus Stop", "Parking", "Medical Center", "Hostel",
             "Cafeteria", "Admin Block", "Student Services", "Exam Hall", "Library",
             "Science Block", "AI Lab", "Seminar Room"]
FEATURE_NAMES = ["urgency", "severity", "time_sensitivity", "crowd_level", "distance"]
FEATURE_LIMITS = [10, 10, 10, 10, 2000]
ROOMS = {
    "AI Lab 1": {"service": "AI Lab", "capacity": 25, "location": "AI Lab"},
    "AI Lab 2": {"service": "AI Lab", "capacity": 15, "location": "AI Lab"},
    "Meeting Room": {"service": "Restricted Room", "capacity": 12, "location": "Admin Block"},
    "Clinic Room": {"service": "Medical", "capacity": 4, "location": "Medical Center"},
    "Seminar Room": {"service": "Seminar", "capacity": 60, "location": "Seminar Room"},
}
