from desk.business_apps import CASE, INCIDENT
from desk.identity_demo import IdentityLab, outcome

if __name__ == "__main__":
    lab = IdentityLab()
    case_token = lab.delegated(CASE)
    print(lab.apps.call(case_token, CASE))
    print(outcome(lab.apps.call, case_token, INCIDENT))
    job_token = lab.autonomous(INCIDENT)
    print(lab.apps.call(job_token, INCIDENT))
