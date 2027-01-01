-- Only the specific native Django paths exercised by this experiment.
-- Login and the recovery email producer use branding.current(), which defers all three logo blobs.
GRANT SELECT(id,revision,display_name,digest) ON billing_instancebranding TO club_web,club_recovery;
-- SELECT FOR UPDATE requires an UPDATE grant on at least one column.
GRANT SELECT ON billing_emailconfiguration TO club_mail,club_consent,club_recovery;
GRANT SELECT ON auth_user TO club_recovery,club_mail;
-- recovery_tokens._initial_recovery joins all three possible owner types even for a user.
GRANT SELECT ON billing_participant,billing_participantfamilymember,billing_camp TO club_recovery,club_mail;
GRANT UPDATE(last_login) ON auth_user TO club_recovery,club_mail;
GRANT UPDATE(updated_at) ON billing_emailconfiguration TO club_recovery;
GRANT SELECT ON billing_pushsubscription,billing_pushmessage TO club_recovery;
GRANT SELECT,UPDATE,DELETE ON billing_accountrecoverydeliveryrequest TO club_recovery;
GRANT SELECT,INSERT,UPDATE,DELETE ON billing_accountrecoverytoken TO club_recovery;
GRANT SELECT,UPDATE ON billing_accountrecoverytoken TO club_mail;
GRANT SELECT,INSERT,DELETE ON billing_emailbatch TO club_recovery;
GRANT SELECT,INSERT ON billing_emaildelivery TO club_recovery;
GRANT SELECT,UPDATE,DELETE ON billing_emaildelivery TO club_mail;
GRANT SELECT,DELETE ON billing_emailbatch TO club_mail;
GRANT SELECT ON billing_loginemailchangerequest,billing_settlementrun TO club_mail;
GRANT SELECT,UPDATE(last_sent_email_delivery_id) ON billing_settlement TO club_mail;
GRANT SELECT,DELETE ON django_session TO club_recovery;
GRANT SELECT ON billing_consentpublicationnoticejob TO club_consent;
GRANT SELECT ON billing_dailysettlementbackupsettings TO club_timer;
