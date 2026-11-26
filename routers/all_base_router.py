from routers.business_service_router import business_service_router
from routers.business_router import business_router
from routers.client.client_router import client_router
from routers.client.notification_router import notification_router
from routers.client.organisation_router import org_router
from routers.client.referral_router import referral_router
from routers.client.vital_router import vital_router
from routers.consultation_router import consultation_router
from routers.admission.bed_router import bed_router
from routers.admission.admission_router import admission_router
from routers.admission.room_router import room_router
from routers.admission.ward_router import ward_router
from routers.lab.lab_router import lab_router
from routers.lab.observation_result_template_router import observation_result_template_router
from routers.lab.queue_router import queue_router
from routers.lab.result_router import result_router
from routers.lab.samples_router import sample_collection_router
from routers.log_router import log_router
from routers.notification_router import user_notification_router
from routers.product_router import product_router
from routers.security_router import security_router
from routers.service_router import service_router
from routers.supply_router import supply_router
from routers.transaction_router import transaction_router
from routers.upload_router import upload_router
from routers.bloodbank_router import bloodbank_router
from routers.bloodbank_dashboard_router import bloodbank_dashboard_router

base_routers = [
    bloodbank_dashboard_router,
    bloodbank_router,
    product_router,
    transaction_router,
    supply_router,
    service_router,
    security_router,
    user_notification_router,
    consultation_router,
    business_service_router,
    business_router,
    ward_router,
    bed_router,
    room_router,
    admission_router,
    log_router,

    # client
    client_router,
    vital_router,
    org_router,
    notification_router,
    referral_router,

    lab_router,
    observation_result_template_router,
    result_router,
    sample_collection_router,
    queue_router,
    upload_router,
]
