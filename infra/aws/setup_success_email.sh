#!/usr/bin/env bash
# One-time administrator setup. Uses existing AWS credentials; never stores them in GitHub.
# REPORT_EMAIL=user@example.com bash infra/aws/setup_success_email.sh
# SNS sends a confirmation email; the recipient must click Confirm subscription once.
set -euo pipefail
: "${REPORT_EMAIL:?Set REPORT_EMAIL to the report recipient}"
if [[ "$REPORT_EMAIL" != *@* || "$REPORT_EMAIL" == *$'\n'* || "$REPORT_EMAIL" == *$'\r'* ]]; then
  echo 'REPORT_EMAIL must be a single email address' >&2
  exit 1
fi
region="${AWS_REGION:-ap-northeast-2}"
role="${DEPLOY_ROLE:-mpri-github-lightsail-deploy}"
topic_name='mpri-success-reports'
topic=$(aws sns create-topic --region "$region" --name "$topic_name" --query TopicArn --output text)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
python3 - "$topic" "$work/policy.json" <<'PY'
import json,sys
with open(sys.argv[2], 'w') as stream:
    json.dump({'Version':'2012-10-17','Statement':[{
        'Sid':'ReportMpriSuccess','Effect':'Allow',
        'Action':['sns:Publish','sns:ListSubscriptionsByTopic'],
        'Resource':sys.argv[1]}]}, stream)
PY
# Add a topic-scoped notification policy; retain the existing Lightsail deployment policy.
aws iam put-role-policy --role-name "$role" --policy-name mpri-success-email \
  --policy-document "file://$work/policy.json"
aws sns list-subscriptions-by-topic --region "$region" --topic-arn "$topic" --output json > "$work/subscriptions.json"
state=$(python3 - "$REPORT_EMAIL" "$work/subscriptions.json" <<'PY'
import json,sys
matches=[s['SubscriptionArn'] for s in json.load(open(sys.argv[2]))['Subscriptions']
         if s['Protocol']=='email' and s['Endpoint']==sys.argv[1]]
print('confirmed' if any(s!='PendingConfirmation' for s in matches) else 'pending' if matches else 'missing')
PY
)
if [ "$state" = missing ]; then
  aws sns subscribe --region "$region" --topic-arn "$topic" --protocol email \
    --notification-endpoint "$REPORT_EMAIL" --return-subscription-arn --output json >/dev/null
  state=pending
fi
printf 'Topic: %s\nSubscription: %s\n' "$topic" "$state"
if [ "$state" = pending ]; then
  echo 'Open the AWS Notifications email and click Confirm subscription to activate reports.'
else
  echo 'Email reporting is ready for successful verified deployments.'
fi
