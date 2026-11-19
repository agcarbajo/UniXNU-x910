/* Fixed labels and numeric error statuses only. Never emit source log text. */
#import <Foundation/Foundation.h>
static NSArray<NSString *> *x910AMSFailureMetadata(NSString *text) {
    if (!text.length) return @[];
    static NSDictionary<NSString *,NSString *> *labels;
    static NSArray<NSRegularExpression *> *patterns;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        labels=@{@"Failed to fetch hardware info":@"hardware_info_missing",
                 @"Failed to locate a mescal entitlement":@"mescal_entitlement_missing",
                 @"No SAP context for signing":@"sap_context_missing",
                 @"Bad SAP session for signing":@"sap_session_invalid",
                 @"Could not SAP prime:":@"sap_prime_failed",
                 @"DeviceIdentity is not supported and level is full.":@"fpdi_full_unsupported",
                 @"Failed to add FPDI signing headers.":@"fpdi_headers_failed",
                 @"Failed to generate mescal signature.":@"mescal_generate_failed",
                 @"Failed to add Mescal headers.":@"mescal_headers_failed",
                 @"Failed to load SAP response dictionary.":@"sap_response_missing",
                 @"Mescal Signature Failed":@"mescal_signature_failed",
                 @"FairPlay Mescal Failed":@"fairplay_mescal_failed",
                 @"Mescal Session Failure":@"mescal_session_failed",
                 @"No Mescal signature was generated.":@"mescal_signature_absent",
                 @"The token request encoder finished with an error.":@"token_encoder_error",
                 @"Token request encoding failed":@"token_encoding_failed"};
        patterns=@[
            [NSRegularExpression regularExpressionWithPattern:@"AMSFairPlayGetHardwareInfo:[^\\r\\n]{0,192}?Failed to fetch hardware info\\. Error = (-?[0-9]{1,11})\\b" options:0 error:nil],
            [NSRegularExpression regularExpressionWithPattern:@"SAPInit failed: (-?[0-9]{1,11})\\b" options:0 error:nil],
            [NSRegularExpression regularExpressionWithPattern:@"Could not SAP prime: (-?[0-9]{1,11})\\b" options:0 error:nil]
        ];
    });
    NSMutableArray *out=[NSMutableArray array];
    for (NSString *phrase in labels) {
        if ([text containsString:phrase])
            [out addObject:[NSString stringWithFormat:@"amsfailure stage=%@",labels[phrase]]];
    }
    NSArray *stages=@[@"hardware_info",@"sap_init",@"sap_prime"];
    for (NSUInteger i=0;i<patterns.count;++i) {
        NSTextCheckingResult *match=[patterns[i] firstMatchInString:text options:0 range:NSMakeRange(0,text.length)];
        if (match.numberOfRanges==2) {
            long long code=[[text substringWithRange:[match rangeAtIndex:1]] longLongValue];
            [out addObject:[NSString stringWithFormat:@"amsfailure stage=%@ status=%lld",stages[i],code]];
        }
    }
    return out;
}
