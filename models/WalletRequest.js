const mongoose = require('mongoose');

const WalletRequestSchema = new mongoose.Schema({
    fvId: { type: mongoose.Schema.Types.ObjectId, ref: 'FieldVisitor', required: true, index: true },
    managerId: { type: mongoose.Schema.Types.ObjectId, ref: 'BranchManager', index: true },
    amount: { type: Number, required: true },
    requestedDate: { type: Date, default: Date.now },
    status: {
        type: String,
        enum: ['pending', 'approved', 'declined'],
        default: 'pending',
        index: true
    },
    fvNote: { type: String },
    managerNote: { type: String },
    isProcessed: { type: Boolean, default: false }
}, {
    timestamps: true,
    collection: 'walletrequests'
});

module.exports = mongoose.model('WalletRequest', WalletRequestSchema);
